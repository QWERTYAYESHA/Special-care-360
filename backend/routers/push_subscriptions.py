"""Browser push subscriptions (optional feature, see push.py)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import push
from firebase_admin_init import get_db
from middleware.auth_middleware import get_current_user
from rate_limit import rate_limited

router = APIRouter(prefix="/api/push", tags=["push"])


class Keys(BaseModel):
    p256dh: str = Field(min_length=16, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class Subscription(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    keys: Keys


class Endpoint(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)


@router.get("/config")
def config(current_user: dict = Depends(get_current_user)):
    return {"enabled": push.enabled(), "publicKey": push.public_key() if push.enabled() else None}


@router.post("/subscriptions", status_code=201)
def subscribe(body: Subscription, current_user: dict = Depends(rate_limited("account"))):
    if not push.enabled():
        raise HTTPException(404, "Device alerts are not enabled on this server.")
    if not push.allowed_endpoint(body.endpoint):
        raise HTTPException(422, "Unsupported push service.")
    # One document per browser. If another user signed in on this browser
    # before, the subscription moves to the current user.
    get_db().collection("pushSubscriptions").document(push.subscription_id(body.endpoint)).set({
        "uid": current_user["uid"], "centerId": current_user.get("centerId"),
        "endpoint": body.endpoint, "keys": body.keys.model_dump(),
        "createdAt": datetime.now(timezone.utc).isoformat(),
    })
    return {"subscribed": True}


@router.post("/subscriptions/remove")
def unsubscribe(body: Endpoint, current_user: dict = Depends(get_current_user)):
    reference = get_db().collection("pushSubscriptions").document(push.subscription_id(body.endpoint))
    snapshot = reference.get()
    if snapshot.exists and (snapshot.to_dict() or {}).get("uid") == current_user["uid"]:
        reference.delete()
    return {"subscribed": False}
