"""Verified identity and server-owned approval/role checks."""
from typing import Optional
import asyncio
from fastapi import HTTPException, Header
from firebase_admin import auth as firebase_auth
from firebase_admin_init import verify_token, get_db

# The first check after start-up downloads Google's signing keys and asks Firebase
# whether the token was revoked, which can exceed a few seconds.
VERIFY_TIMEOUT_S = 15

# Failures that say nothing about the token itself: the check could not be completed.
_CHECK_UNAVAILABLE = (asyncio.TimeoutError, firebase_auth.CertificateFetchError, ConnectionError)


async def get_verified_identity(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing or invalid Authorization header")
    try:
        claims = await asyncio.wait_for(asyncio.to_thread(verify_token, authorization[7:]),
                                        timeout=VERIFY_TIMEOUT_S)
    except _CHECK_UNAVAILABLE:
        raise HTTPException(503, "Sign-in could not be verified just now. Please try again.",
                            headers={"Retry-After": "10"})
    except Exception:
        raise HTTPException(401, "Invalid or revoked token")
    uid = claims.get("uid")
    if not isinstance(uid, str) or not uid or "/" in uid:
        raise HTTPException(401, "Invalid or revoked token")
    return {"uid": uid, "email": claims.get("email", ""), "claims": claims}



async def get_current_user(
    authorization: Optional[str] = Header(None),
) -> dict:
    identity = await get_verified_identity(authorization)
    uid = identity["uid"]

    reference = get_db().collection("users").document(uid)
    snapshot = await asyncio.to_thread(reference.get)
    
    if not snapshot.exists:
        raise HTTPException(403, "An approved account profile is required")

    profile = snapshot.to_dict() or {}
    role = profile.get("role")
    status = profile.get("status")
    center_id = profile.get("centerId")
    if (profile.get("uid") != uid or status != "approved"
            or role not in ("admin", "teacher", "therapist", "parent")
            or not isinstance(center_id, str) or not center_id.strip()):
        raise HTTPException(403, "An approved account profile is required")

    return {
        "uid": uid,
        "email": identity.get("email", ""),
        "role": role,
        "status": status,
        "centerId": center_id,
        "name": profile.get("name") or "",
    }



def require_approved(user: dict):
    if (user.get("status") != "approved" or not user.get("uid")
            or not user.get("centerId") or user.get("role") not in
            ("admin", "teacher", "therapist", "parent")):
        raise HTTPException(403, "An approved account is required")


def require_role(user: dict, allowed_roles: list[str]):
    require_approved(user)
    if user.get("role") not in allowed_roles:
        raise HTTPException(403, "Role is not authorized for this action")
