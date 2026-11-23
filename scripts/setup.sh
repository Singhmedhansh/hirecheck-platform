#!/usr/bin/env bash
# HireCheck setup for macOS / Linux. Safe to run again.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
fail() { echo; echo "Setup stopped: $1" >&2; exit 1; }

PY=""
for c in python3.13 python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || fail "Python 3.12 or newer was not found. Install it (https://www.python.org/downloads/ or your package manager) and run this again."
command -v node >/dev/null 2>&1 || fail "Node.js was not found. Install the LTS version from https://nodejs.org/ and run this again."
node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>20||(a===20&&b>=9)?0:1)' || fail "Node.js 20.9 or newer is required."

echo "==> Creating the Python environment"
cd "$ROOT/backend"
[ -d .venv ] || "$PY" -m venv .venv
VENV_PY="$ROOT/backend/.venv/bin/python"
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet -r requirements.txt

cd "$ROOT"
if [ ! -f .env ]; then
  cp .env.example .env
  KEY="$("$VENV_PY" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
  SECRET="$("$VENV_PY" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  "$VENV_PY" - "$KEY" "$SECRET" <<'EOF'
import sys, re, pathlib
key, secret = sys.argv[1:3]
p = pathlib.Path(".env"); t = p.read_text()
t = re.sub(r"^APP_ENCRYPTION_KEY=.*$", f"APP_ENCRYPTION_KEY={key}", t, flags=re.M)
t = re.sub(r"^APP_SECRET_KEY=.*$", f"APP_SECRET_KEY={secret}", t, flags=re.M)
p.write_text(t)
EOF
  echo "Created .env with a fresh encryption key. Add AI/search keys there later (all optional)."
fi

echo "==> Creating the database"
cd "$ROOT/backend" && "$VENV_PY" -m alembic upgrade head

echo "==> Installing the web app"
cd "$ROOT/frontend" && npm install --no-audit --no-fund

echo
echo "Setup complete. Start everything with:  ./scripts/start-dev.sh"
