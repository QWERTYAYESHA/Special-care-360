from fastapi import APIRouter, HTTPException, Depends
from firebase_admin_init import get_db
from middleware.auth_middleware import get_current_user, require_role
from middleware.student_access import valid_id
from datetime import datetime, timezone
from audit import record_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


# Self-registration (/register and /profile) was removed: accounts are created
# only by an admin through POST /api/admin/users (routers/accounts.py).


@router.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    """Return current user's Firestore profile."""
    try:
        db = get_db()
        doc = db.collection("users").document(current_user["uid"]).get()
        if not doc.exists:
            raise HTTPException(status_code=404, detail="User profile not found")
        return {**doc.to_dict(), "uid": current_user["uid"]}
    except RuntimeError:
        raise HTTPException(503, "Identity service unavailable")


@router.post("/offboard/{uid}")
def offboard_user(uid: str, current_user: dict = Depends(get_current_user)):
    require_role(current_user, ["admin"])
    valid_id(uid)
    if uid == current_user["uid"]:
        raise HTTPException(400, "Cannot offboard yourself")
    db = get_db()
    reference = db.collection("users").document(uid)
    snapshot = reference.get()
    if not snapshot.exists or (snapshot.to_dict() or {}).get("centerId") != current_user["centerId"]:
        raise HTTPException(403, "User access denied")
    reference.update({"status": "disabled", "disabledAt": datetime.now(timezone.utc).isoformat()})
    from firebase_admin import auth as firebase_auth
    try:
        firebase_auth.update_user(uid, disabled=True)
        firebase_auth.revoke_refresh_tokens(uid)
    except Exception:
        record_audit(db, current_user, "user.offboard", "user", uid, summary="Disabled account; identity revocation needs retry")
        raise HTTPException(503, "Database access revoked; identity revocation needs retry")
    record_audit(db, current_user, "user.offboard", "user", uid, summary="Disabled account and revoked sign-in")
    return {"message": "User access revoked"}
