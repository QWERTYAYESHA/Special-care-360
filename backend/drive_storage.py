"""Temporary demo file storage in one private Google Drive folder.

Selected with FILE_STORAGE_BACKEND=drive while the Firebase project stays on
the free Spark plan (Firebase Storage needs Blaze). `file_storage` calls into
this module, so the routers do not know which backend is in use.

How it works:
- The backend acts as the folder owner's Google account through an OAuth
  refresh token (DRIVE_REFRESH_TOKEN, created once by `drive_signin.py`) with
  the `drive.file` scope: it can only see files it created itself.
- Each stored object is a Drive file named after its storage key
  (e.g. `student-documents/<student>/<document>`) inside DRIVE_FOLDER_ID.
- Files are never shared. Browsers fetch them through `GET /api/files/<token>`
  (`routers/file_links.py`): the API issues a five-minute HMAC-signed token only
  after its usual access check, and streams the bytes from Drive.

Not for real children's data: Drive has no data-residency choice, no
point-in-time recovery, and modest rate limits. Swap back to Firebase Storage
by unsetting FILE_STORAGE_BACKEND.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import threading
import time
from pathlib import Path

from fastapi import HTTPException

logger = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/drive.file"
API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
LINK_SECONDS = 300
TIMEOUT = 180

_lock = threading.Lock()
_session = None
_ids: dict[str, dict] = {}  # storage key -> {"id", "mimeType"}


def folder_id() -> str:
    value = os.getenv("DRIVE_FOLDER_ID", "").strip()
    if not value:
        raise HTTPException(503, "File storage has not been configured.")
    return value


def client_config(path: str | None = None) -> dict:
    name = path or os.getenv("DRIVE_OAUTH_CLIENT_FILE", "drive_oauth_client.json")
    file = Path(name)
    if not file.is_absolute():
        file = Path(__file__).resolve().parent / file
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        return data.get("installed") or data["web"]
    except Exception as exc:
        logger.error("Drive OAuth client file is missing or unreadable: %s", file.name)
        raise HTTPException(503, "File storage has not been configured.") from exc


def _refresh_token() -> str:
    token = os.getenv("DRIVE_REFRESH_TOKEN", "").strip()
    if not token:
        raise HTTPException(503, "File storage has not been configured. Run drive_signin.py once.")
    return token


def session():
    """One authorised HTTP session per process; access tokens refresh themselves."""
    global _session
    with _lock:
        if _session is None:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2.credentials import Credentials

            cfg = client_config()
            creds = Credentials(
                None, refresh_token=_refresh_token(), token_uri=cfg["token_uri"],
                client_id=cfg["client_id"], client_secret=cfg["client_secret"], scopes=[SCOPE],
            )
            _session = AuthorizedSession(creds)
        return _session


def ensure_configured() -> None:
    folder_id()
    session()


def _lookup(key: str) -> dict | None:
    cached = _ids.get(key)
    if cached:
        return cached
    # Keys are validated by file_storage (letters, digits, / _ . -), so no quotes to escape.
    query = f"name = '{key}' and '{folder_id()}' in parents and trashed = false"
    response = session().get(API, params={"q": query, "fields": "files(id,mimeType)", "pageSize": 2,
                                          "spaces": "drive"}, timeout=30)
    if response.status_code != 200:
        logger.error("Drive lookup failed: HTTP %s", response.status_code)
        raise HTTPException(502, "Could not reach file storage.")
    files = response.json().get("files", [])
    if not files:
        return None
    _ids[key] = files[0]
    return files[0]


def put(key: str, data: bytes, content_type: str) -> None:
    try:
        if _lookup(key):  # never overwrite, as with Firebase Storage
            raise HTTPException(502, "Could not save the file in private storage.")
        start = session().post(
            UPLOAD, params={"uploadType": "resumable", "fields": "id,mimeType"},
            json={"name": key, "parents": [folder_id()], "mimeType": content_type},
            headers={"X-Upload-Content-Type": content_type, "X-Upload-Content-Length": str(len(data))},
            timeout=30,
        )
        if start.status_code != 200 or "Location" not in start.headers:
            logger.error("Drive upload start failed: HTTP %s %s", start.status_code, start.text[:300])
            raise HTTPException(502, "Could not save the file in private storage.")
        done = session().put(start.headers["Location"], data=data,
                             headers={"Content-Type": content_type}, timeout=TIMEOUT)
        if done.status_code not in (200, 201):
            logger.error("Drive upload failed: HTTP %s", done.status_code)
            raise HTTPException(502, "Could not save the file in private storage.")
        _ids[key] = done.json()
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Drive upload failed for %s", key)
        raise HTTPException(502, "Could not save the file in private storage.") from exc


def delete(key: str) -> None:
    """Delete a file; a missing file counts as deleted."""
    try:
        found = _lookup(key)
        if not found:
            return
        response = session().delete(f"{API}/{found['id']}", timeout=30)
        _ids.pop(key, None)
        if response.status_code not in (200, 204, 404):
            logger.error("Drive delete failed: HTTP %s", response.status_code)
            raise HTTPException(502, "Could not delete the stored file.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Drive delete failed for %s", key)
        raise HTTPException(502, "Could not delete the stored file.") from exc


def read(key: str, max_bytes: int) -> bytes:
    found = _lookup(key)
    if not found:
        raise HTTPException(502, "Could not read the stored file.")
    try:
        response = session().get(f"{API}/{found['id']}", params={"alt": "media"}, timeout=TIMEOUT)
    except Exception as exc:
        raise HTTPException(502, "Could not read the stored file.") from exc
    if response.status_code != 200:
        raise HTTPException(502, "Could not read the stored file.")
    data = response.content
    if not 0 < len(data) <= max_bytes:
        raise HTTPException(502, "Stored file has an unexpected size.")
    return data


def open_stream(key: str, range_header: str | None):
    """Start streaming a file from Drive. Returns (requests response, mimeType)."""
    found = _lookup(key)
    if not found:
        raise HTTPException(404, "File not found.")
    headers = {"Range": range_header} if range_header else {}
    response = session().get(f"{API}/{found['id']}", params={"alt": "media"}, headers=headers,
                             stream=True, timeout=TIMEOUT)
    if response.status_code not in (200, 206):
        response.close()
        if response.status_code == 416:
            raise HTTPException(416, "Requested range not satisfiable.")
        raise HTTPException(502, "Could not read the stored file.")
    return response, found.get("mimeType") or "application/octet-stream"


# --- Short-lived links -------------------------------------------------------

def _link_key() -> bytes:
    secret = os.getenv("FILE_LINK_SECRET", "").strip() or _refresh_token()
    return hashlib.sha256(b"care360-file-link:" + secret.encode()).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(key: str, download_name: str | None, now: float | None = None) -> str:
    payload = _b64(json.dumps({"k": key, "n": download_name, "e": int((now or time.time()) + LINK_SECONDS)},
                              separators=(",", ":")).encode())
    signature = _b64(hmac.new(_link_key(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def read_token(token: str, now: float | None = None) -> tuple[str, str | None]:
    try:
        payload, signature = token.split(".", 1)
        expected = _b64(hmac.new(_link_key(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        data = json.loads(_unb64(payload))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(404, "This link is invalid.")
    if data.get("e", 0) < (now or time.time()):
        raise HTTPException(410, "This link has expired. Open the file again from the app.")
    return data["k"], data.get("n")


def public_api_base() -> str:
    """PUBLIC_API_URL as an absolute URL. A bare host (no scheme) is treated as https;
    without this the browser resolves the link relative to the current page."""
    base = os.getenv("PUBLIC_API_URL", "").strip().rstrip("/") or "http://localhost:8000"
    if "://" not in base:
        local = base.startswith(("localhost", "127.0.0.1"))
        base = ("http://" if local else "https://") + base
    return base


def signed_url(key: str, download_name: str | None = None) -> str:
    return f"{public_api_base()}/api/files/{make_token(key, download_name)}"
