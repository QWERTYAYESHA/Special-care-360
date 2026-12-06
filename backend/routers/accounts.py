"""Admin-only account creation.

Accounts are never self-created. An approved admin creates each login and its
profile here, in the admin's own centre, with the Admin SDK; the Firestore rules
refuse any client-side `users` create. If the profile write fails, the new
login is deleted so no orphaned account is left behind.

The admin does not choose a password. The login gets a long random one nobody
knows, and the new user receives an email with a link to set their own
(account_invite.py), then signs in with their email and that password.
"""
import logging
import re
import secrets
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from account_invite import send_account_invite
from audit import record_audit
from firebase_admin_init import get_db, is_placeholder_mode
from middleware.auth_middleware import require_role
from rate_limit import rate_limited

router = APIRouter(prefix="/api/admin/users", tags=["accounts"])
logger = logging.getLogger(__name__)

EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    role: Literal["admin", "teacher", "therapist", "parent", "caregiver"]
    subRole: Optional[str] = Field(default=None, max_length=60)

    @field_validator("name", "subRole")
    @classmethod
    def strip(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL.fullmatch(value):
            raise ValueError("Enter a valid email address")
        return value


@router.post("", status_code=201)
def create_account(body: AccountCreate, current_user: dict = Depends(rate_limited("account"))):
    require_role(current_user, ["admin"])
    if not body.name:
        raise HTTPException(422, "Enter the person's name.")
    if is_placeholder_mode():
        raise HTTPException(503, "Account creation requires the Firebase service account.")
    from firebase_admin import auth as firebase_auth

    try:
        # Random and never shown: the user replaces it through the emailed link.
        login = firebase_auth.create_user(email=body.email, password=secrets.token_urlsafe(32),
                                          display_name=body.name, email_verified=False)
    except firebase_auth.EmailAlreadyExistsError:
        raise HTTPException(409, "An account with this email already exists.")
    except ValueError as err:  # e.g. email rejected by Firebase
        raise HTTPException(422, str(err)) from err
    except Exception as err:
        logger.exception("Firebase Auth user creation failed")
        raise HTTPException(503, "Could not create the login. Please try again.") from err

    uid = login.uid
    profile = {
        "uid": uid, "name": body.name, "email": body.email, "role": body.role,
        "centerId": current_user["centerId"], "status": "approved",
        "createdAt": datetime.now(timezone.utc).isoformat(), "createdBy": current_user["uid"],
    }
    if body.subRole and body.role in ("teacher", "therapist", "admin"):
        profile["subRole"] = body.subRole

    db = get_db()
    try:
        db.collection("users").document(uid).create(profile)
    except Exception as err:
        logger.exception("Profile write failed; removing the new login %s", uid)
        try:
            firebase_auth.delete_user(uid)
        except Exception:
            logger.exception("Could not remove orphaned login %s; delete it in the Firebase console", uid)
        raise HTTPException(503, "Could not save the account profile, so the login was removed. Please try again.") from err

    record_audit(db, current_user, f"user.create.{body.role}", "user", uid,
                 summary=f"Created {body.role} account for {body.email}")
    invite = send_account_invite(firebase_auth, body.name, body.email, body.role)
    return {"id": uid, "name": body.name, "email": body.email, "role": body.role, "inviteEmail": invite}
