#!/bin/bash
# Special Care 360 on a LOCAL database: Firebase emulators + backend + frontend.
# Nothing here touches the online Firebase project, and there is no daily quota.
#
#   ./run-local.sh            start with the demo data saved in emulator-data/
#   ./run-local.sh --reseed   rebuild the demo data from scratch first
#
# First time on a machine: run ./setup-local.sh once. The demo logins are created on
# first start from DEMO_PW (asked for if not set). Stop with Ctrl+C: your changes
# are saved back to emulator-data/ as the local database shuts down.

set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"
PROJECT="special-care-360"

# ── Java: use the one on PATH, else the copy setup-local.sh downloaded ───────────
if ! command -v java >/dev/null 2>&1; then
    for dir in "$ROOT/.tools/jdk"/*/bin "${LOCALAPPDATA:-/nonexistent}/jdk21"/*/bin; do
        [ -x "$dir/java" ] || [ -x "$dir/java.exe" ] && { export PATH="$dir:$PATH"; break; }
    done
fi
command -v java >/dev/null 2>&1 || { echo "Java 21 not found. Run ./setup-local.sh first."; exit 1; }
command -v firebase >/dev/null 2>&1 || { echo "Firebase CLI not found. Run ./setup-local.sh first."; exit 1; }
if [ -x "backend/venv/Scripts/python.exe" ]; then PY="$ROOT/backend/venv/Scripts/python.exe"
elif [ -x "backend/venv/bin/python" ]; then PY="$ROOT/backend/venv/bin/python"
else echo "No backend virtualenv. Run ./setup-local.sh first."; exit 1; fi
[ -d frontend/node_modules ] || { echo "Frontend packages missing. Run ./setup-local.sh first."; exit 1; }

# ── Local settings: these win over backend/.env and frontend/.env.local ──────────
export FIRESTORE_EMULATOR_HOST=127.0.0.1:8087
export FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099
export FIREBASE_PROJECT_ID="$PROJECT"
export FIRESTORE_DATABASE=""
export ALLOWED_ORIGINS="http://localhost:3000,http://127.0.0.1:3000"
export FRONTEND_URL="http://localhost:3000"
export PUBLIC_API_URL="http://localhost:8000"
export RUN_BACKGROUND_JOBS=false
export NEXT_PUBLIC_USE_FIREBASE_EMULATORS=true
export NEXT_PUBLIC_FIREBASE_PROJECT_ID="$PROJECT"
export NEXT_PUBLIC_FIREBASE_API_KEY="local-emulator"
export NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN="$PROJECT.firebaseapp.com"
export NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET="$PROJECT.appspot.com"
export NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID="0"
export NEXT_PUBLIC_FIREBASE_APP_ID="local-emulator"
export NEXT_PUBLIC_FIRESTORE_DATABASE=""
export NEXT_PUBLIC_API_URL="http://localhost:8000"
export PYTHONIOENCODING=utf-8

for port in 3000 8000 8087 9099; do
    if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
        echo "Port $port is already in use. Stop the other server (or close its window) and try again."
        exit 1
    fi
done

ask_password() {
    if [ -z "$DEMO_PW" ]; then
        echo "The demo logins need a password (your group leader will tell you which one)."
        read -r -s -p "Demo password: " DEMO_PW; echo
        [ -n "$DEMO_PW" ] || { echo "No password given."; exit 1; }
    fi
    export DEMO_PW SEED_PARENT_PASSWORD="$DEMO_PW"
}

cleanup() {
    trap - SIGINT SIGTERM EXIT
    echo ""
    echo "Stopping... (saving the local database to emulator-data/)"
    [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null
    [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null
    if [ -n "$EMU_PID" ]; then
        kill -INT "$EMU_PID" 2>/dev/null
        wait "$EMU_PID" 2>/dev/null
    fi
    echo "Stopped."
    exit 0
}
trap cleanup SIGINT SIGTERM EXIT

RESEED=false
[ "$1" = "--reseed" ] && RESEED=true
if $RESEED; then
    rm -rf emulator-data/firestore_export emulator-data/auth_export emulator-data/firebase-export-metadata.json
fi
mkdir -p emulator-data
IMPORT=()
[ -f emulator-data/firebase-export-metadata.json ] && IMPORT=(--import ./emulator-data)
# Sign-ins are not in git (plain-text passwords). Start from an empty set, which the
# emulator requires when the saved data lists one; they are created further down.
NEED_LOGINS=false
if [ ${#IMPORT[@]} -gt 0 ] && [ ! -f emulator-data/auth_export/accounts.json ]; then
    mkdir -p emulator-data/auth_export
    echo '{"kind":"identitytoolkit#DownloadAccountResponse","users":[]}' > emulator-data/auth_export/accounts.json
    echo '{"signIn":{"allowDuplicateEmails":false},"emailPrivacyConfig":{"enableImprovedEmailPrivacy":false}}' > emulator-data/auth_export/config.json
    NEED_LOGINS=true
fi

echo "Starting the local database (Firestore :8087, sign-in :9099)..."
firebase emulators:start --only auth,firestore --project "$PROJECT" "${IMPORT[@]}" \
    --export-on-exit ./emulator-data > emulator.log 2>&1 &
EMU_PID=$!
for _ in $(seq 1 90); do
    grep -q "All emulators ready" emulator.log 2>/dev/null && break
    kill -0 "$EMU_PID" 2>/dev/null || { echo "The local database failed to start; see emulator.log"; exit 1; }
    sleep 2
done
grep -q "All emulators ready" emulator.log || { echo "The local database did not start in time; see emulator.log"; exit 1; }

if $RESEED || [ ${#IMPORT[@]} -eq 0 ]; then
    ask_password
    echo "Creating the demo data..."
    (cd backend && "$PY" seed_local.py)
elif $NEED_LOGINS; then
    ask_password
    echo "Creating the demo logins on this machine..."
    (cd backend && "$PY" seed_local.py --logins-only)
fi

echo "Starting the backend on :8000..."
(cd backend && exec "$PY" -m uvicorn main:app --port 8000) &
BACKEND_PID=$!

echo "Starting the frontend on :3000 (the first page load compiles, give it a minute)..."
(cd frontend && exec npx next dev -p 3000) &
FRONTEND_PID=$!

echo ""
echo "=================================================================="
echo " Special Care 360 is running on the LOCAL database"
echo "   Open:   http://localhost:3000"
echo "   Logins: admin@ / teacher@ / therapist@ / parent@specialcare360.com"
echo "           with the demo password"
echo " Press Ctrl+C to stop. Your changes are saved to emulator-data/."
echo "=================================================================="
wait
