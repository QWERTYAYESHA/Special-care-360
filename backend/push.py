"""Optional Web Push for panic alerts and missed medication doses.

Off unless VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY are set (generate them with
`python generate_vapid_keys.py`). In-app notifications are the system of
record; a push is a best-effort extra that never delays or fails them.

Subscriptions live in the server-only `pushSubscriptions` collection, one
document per browser (id = SHA-256 of the endpoint), owned by one user.

Payloads are encrypted end to end, but they are shown on lock screens, so they
name the event and place only: no child's name, medication or diagnosis.
"""
import hashlib
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push")

# The server POSTs to the endpoint a browser registers, so only real push
# services are accepted; anything else would let a client aim the server at
# internal addresses.
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
PUSH_HOST_SUFFIXES = (".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")


def public_key() -> str:
    return os.getenv("VAPID_PUBLIC_KEY", "").strip()


def enabled() -> bool:
    return bool(public_key() and os.getenv("VAPID_PRIVATE_KEY", "").strip())


def allowed_endpoint(endpoint: str) -> bool:
    try:
        url = urlparse(endpoint)
    except ValueError:
        return False
    host = (url.hostname or "").lower()
    return (url.scheme == "https" and not url.username and not url.password and url.port in (None, 443)
            and (host in PUSH_HOSTS or host.endswith(PUSH_HOST_SUFFIXES)))


def subscription_id(endpoint: str) -> str:
    return hashlib.sha256(endpoint.encode()).hexdigest()


def send_to_users(db, uids, title: str, body: str, url: str = "/dashboard", tag: str = "care360") -> int:
    """Push to every browser the users have subscribed. Returns pushes accepted.

    Gone subscriptions (404/410) are deleted. Every other failure is logged and
    skipped: a push must never take a care workflow down with it.
    """
    if not enabled():
        return 0
    from pywebpush import WebPushException, webpush

    payload = json.dumps({"title": title[:80], "body": body[:200], "url": url, "tag": tag})
    claims = {"sub": os.getenv("VAPID_SUBJECT", "mailto:admin@example.invalid")}
    sent = 0
    for uid in sorted({u for u in uids if u}):
        try:
            subscriptions = list(db.collection("pushSubscriptions").where("uid", "==", uid).stream())
        except Exception:
            logger.exception("Could not read push subscriptions")
            continue
        for snapshot in subscriptions:
            sub = snapshot.to_dict() or {}
            if not allowed_endpoint(str(sub.get("endpoint", ""))):
                continue
            try:
                webpush({"endpoint": sub["endpoint"], "keys": sub.get("keys", {})}, payload,
                        vapid_private_key=os.environ["VAPID_PRIVATE_KEY"].strip(), vapid_claims=dict(claims),
                        ttl=3600, timeout=5)
                sent += 1
            except WebPushException as err:
                status = getattr(getattr(err, "response", None), "status_code", None)
                if status in (404, 410):
                    try:
                        snapshot.reference.delete()
                    except Exception:
                        logger.warning("Could not delete expired push subscription", exc_info=True)
                else:
                    logger.warning("Push rejected (status %s)", status)
            except Exception:
                logger.warning("Push failed", exc_info=True)
    return sent


def notify_async(db, uids, title: str, body: str, url: str = "/dashboard", tag: str = "care360") -> None:
    """Send in the background; returns immediately."""
    if not enabled():
        return
    recipients = list(uids)

    def run():
        try:
            send_to_users(db, recipients, title, body, url, tag)
        except Exception:
            logger.exception("Push delivery failed")

    _pool.submit(run)
