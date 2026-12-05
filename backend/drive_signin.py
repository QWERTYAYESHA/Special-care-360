"""One-time Google sign-in for the temporary Drive file storage.

    cd backend && .\\venv\\Scripts\\activate && python drive_signin.py

Opens the browser; sign in with the Google account that should hold the files
and allow access. The script then:
  1. saves DRIVE_REFRESH_TOKEN in backend/.env (never printed);
  2. checks it can write to DRIVE_FOLDER_ID by saving and deleting a tiny test file;
  3. if the app cannot use that folder (the `drive.file` permission only covers
     files and folders the app created), creates its own folder
     "Care360 Demo Uploads" in My Drive and saves that id as DRIVE_FOLDER_ID.

Needs backend/drive_oauth_client.json (a "Desktop app" OAuth client).
"""
import base64
import hashlib
import http.server
import os
import re
import secrets
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ENV = HERE / ".env"
load_dotenv(ENV)
sys.path.insert(0, str(HERE))

import drive_storage  # noqa: E402

API = drive_storage.API


def set_env(name: str, value: str) -> None:
    text = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
    newline = "\r\n" if "\r\n" in text else "\n"
    line = f"{name}={value}"
    pattern = re.compile(rf"^{re.escape(name)}=.*$", re.M)
    if pattern.search(text):
        text = pattern.sub(lambda _: line, text)
    else:
        text = text.rstrip("\r\n") + newline + line + newline
    ENV.write_text(text, encoding="utf-8", newline="")
    os.environ[name] = value


def sign_in(cfg: dict) -> str:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    result: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get("state", [""])[0] == state:
                result.update({k: v[0] for k, v in query.items()})
            ok = "code" in result
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            message = "Signed in. You can close this tab and return to the terminal." if ok else \
                "Sign-in did not complete. Return to the terminal."
            self.wfile.write(f"<p style='font-family:sans-serif'>{message}</p>".encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}/"
    url = cfg["auth_uri"] + "?" + urllib.parse.urlencode({
        "client_id": cfg["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": drive_storage.SCOPE, "access_type": "offline", "prompt": "consent",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    print("Opening the browser for Google sign-in. If it does not open, visit:\n" + url + "\n")
    webbrowser.open(url)
    thread.join(timeout=300)
    server.server_close()
    if "code" not in result:
        sys.exit(f"Sign-in failed or timed out ({result.get('error', 'no response')}).")

    token = requests.post(cfg["token_uri"], data={
        "code": result["code"], "client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier,
    }, timeout=30)
    body = token.json()
    if token.status_code != 200 or "refresh_token" not in body:
        sys.exit(f"Token exchange failed: {body.get('error', token.status_code)} {body.get('error_description', '')}")
    return body["refresh_token"]


def can_write(session, folder: str) -> bool:
    if not folder:
        return False
    response = session.post(drive_storage.UPLOAD, params={"uploadType": "multipart", "fields": "id"},
                            files={"metadata": (None, '{"name":"care360-setup-check","parents":["%s"]}' % folder,
                                                "application/json"),
                                   "file": ("check.txt", b"ok", "text/plain")}, timeout=30)
    if response.status_code != 200:
        return False
    session.delete(f"{API}/{response.json()['id']}", timeout=30)
    return True


def main():
    cfg = drive_storage.client_config()
    refresh_token = sign_in(cfg)
    set_env("DRIVE_REFRESH_TOKEN", refresh_token)
    print("Saved DRIVE_REFRESH_TOKEN in backend/.env")

    drive_storage._session = None
    session = drive_storage.session()
    folder = os.getenv("DRIVE_FOLDER_ID", "").strip()
    if can_write(session, folder):
        print(f"Checked: the app can save files in folder {folder}.")
    else:
        print("The app cannot use that folder (it may only use folders it created). Creating its own folder...")
        created = session.post(API, params={"fields": "id"}, json={
            "name": "Care360 Demo Uploads", "mimeType": "application/vnd.google-apps.folder"}, timeout=30)
        if created.status_code != 200:
            sys.exit(f"Could not create the folder: HTTP {created.status_code}")
        folder = created.json()["id"]
        set_env("DRIVE_FOLDER_ID", folder)
        if not can_write(session, folder):
            sys.exit("Created the folder but could not save a test file in it.")
        print(f"Created 'Care360 Demo Uploads' in My Drive (id {folder}) and saved it as DRIVE_FOLDER_ID.")
    set_env("FILE_STORAGE_BACKEND", "drive")
    print("Done. Restart the backend so it picks up the new settings.")


if __name__ == "__main__":
    main()
