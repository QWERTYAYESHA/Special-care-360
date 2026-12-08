#!/bin/bash
# One-time setup for running Special Care 360 on a local database.
# Run from the project folder in Git Bash (Windows) or a terminal (macOS/Linux):
#
#   ./setup-local.sh
#
# Installs what ./run-local.sh needs: Java 21 (a private copy in .tools/, no admin
# rights needed), the Firebase CLI, the backend virtualenv and the frontend packages.
# Safe to run again; it skips whatever is already in place.

set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"
step() { echo ""; echo "== $1"; }

step "Checking Node.js and Python"
command -v node >/dev/null 2>&1 || { echo "Node.js is missing. Install Node 20+ from https://nodejs.org and run this again."; exit 1; }
PYTHON=""
for candidate in python3 python py; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null; then
        PYTHON="$candidate"; break
    fi
done
[ -n "$PYTHON" ] || { echo "Python 3.10+ is missing. Install it from https://python.org and run this again."; exit 1; }
echo "Node $(node -v), $("$PYTHON" --version)"

step "Java 21 (for the local database)"
have_java() { java -version 2>&1 | grep -Eq 'version "(2[1-9]|[3-9][0-9])'; }
for dir in "$ROOT/.tools/jdk"/*/bin "$ROOT/.tools/jdk"/*/Contents/Home/bin; do
    [ -d "$dir" ] && export PATH="$dir:$PATH"
done
if have_java; then
    echo "Found: $(java -version 2>&1 | head -1)"
else
    echo "Downloading a private copy of Java 21 (about 200 MB) into .tools/jdk ..."
    mkdir -p .tools/jdk
    case "$(uname -s)" in
        MINGW*|MSYS*|CYGWIN*) os=windows; ext=zip ;;
        Darwin) os=mac; ext=tar.gz ;;
        *) os=linux; ext=tar.gz ;;
    esac
    case "$(uname -m)" in arm64|aarch64) arch=aarch64 ;; *) arch=x64 ;; esac
    curl -fL -o ".tools/jdk.$ext" "https://api.adoptium.net/v3/binary/latest/21/ga/$os/$arch/jdk/hotspot/normal/eclipse"
    if [ "$ext" = zip ]; then
        powershell.exe -NoProfile -Command "Expand-Archive -Force -Path '.tools/jdk.zip' -DestinationPath '.tools/jdk'"
    else
        tar -xzf ".tools/jdk.$ext" -C .tools/jdk
    fi
    rm -f ".tools/jdk.$ext"
    for dir in "$ROOT/.tools/jdk"/*/bin "$ROOT/.tools/jdk"/*/Contents/Home/bin; do
        [ -d "$dir" ] && export PATH="$dir:$PATH"
    done
    have_java || { echo "Java could not be set up. Install Temurin 21 from https://adoptium.net instead."; exit 1; }
    echo "Installed: $(java -version 2>&1 | head -1)"
fi

step "Firebase CLI"
if command -v firebase >/dev/null 2>&1; then
    echo "Found: firebase $(firebase --version)"
else
    npm install -g firebase-tools
fi

step "Backend packages (backend/venv)"
cd "$ROOT/backend"
[ -d venv ] || "$PYTHON" -m venv venv
if [ -x venv/Scripts/python.exe ]; then VPY=venv/Scripts/python.exe; else VPY=venv/bin/python; fi
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet -r requirements.txt
echo "Backend ready."

step "Frontend packages (frontend/node_modules)"
cd "$ROOT/frontend"
npm install --no-audit --no-fund
echo "Frontend ready."

cd "$ROOT"
echo ""
echo "=================================================================="
echo " Setup complete. Start everything with:"
echo "     ./run-local.sh"
echo " The first start asks for the demo password (ask your group leader)."
echo " AI features also need the AI key in backend/.env (COHERE_API_KEY);"
echo " everything else works without any keys."
echo "=================================================================="
