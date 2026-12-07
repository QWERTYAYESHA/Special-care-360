"""Start the API on a host that keeps secrets in environment variables (Railway).

The backend reads its Firebase service-account key and its Google Drive OAuth
client from files. A host like Railway cannot hold those files, so their JSON
goes into variables instead, and this script writes each one to a private
temporary file and points the backend at it before starting uvicorn:

    FIREBASE_SERVICE_ACCOUNT_JSON -> FIREBASE_SERVICE_ACCOUNT_PATH
    DRIVE_OAUTH_CLIENT_JSON       -> DRIVE_OAUTH_CLIENT_FILE

A variable that is absent is skipped, so local runs with real files still work.
A variable that is present but is not valid JSON stops the start-up with a
message naming the variable (never its contents), which is easier to diagnose
than the backend failing later on a half-pasted key.

    python railway_start.py [uvicorn options]   # binds 0.0.0.0:$PORT (default 8000)

The Docker image starts through this script too (Railway builds backend/ with
its Dockerfile), so the variables work whichever way the host builds it.
"""
import json
import os
import sys
import tempfile

FILES = {
    "FIREBASE_SERVICE_ACCOUNT_JSON": "FIREBASE_SERVICE_ACCOUNT_PATH",
    "DRIVE_OAUTH_CLIENT_JSON": "DRIVE_OAUTH_CLIENT_FILE",
}


def write_secret_files(env=os.environ) -> list[str]:
    """Write each JSON variable to a 0600 file; return the variable names used."""
    used = []
    folder = None
    for source, target in FILES.items():
        raw = env.get(source, "").strip()
        if not raw:
            continue
        try:
            json.loads(raw)
        except ValueError:
            sys.exit(f"[start] {source} is set but is not valid JSON. Paste the whole file again.")
        folder = folder or tempfile.mkdtemp(prefix="sc360-secrets-")
        path = os.path.join(folder, target.lower() + ".json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
        env[target] = path
        used.append(source)
    return used


def main() -> None:
    used = write_secret_files()
    print(f"[start] secret files written from: {', '.join(used) or 'none'}", flush=True)
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    port = os.environ.get("PORT", "8000")
    # Extra arguments (the Dockerfile's --workers, --proxy-headers, ...) go to uvicorn.
    os.execvp(sys.executable, [sys.executable, "-m", "uvicorn", "main:app",
                               "--host", "0.0.0.0", "--port", port, *sys.argv[1:]])


if __name__ == "__main__":
    main()
