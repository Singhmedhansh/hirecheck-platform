#!/usr/bin/env bash
# Starts the API, the background worker and the web app. Ctrl+C stops all three.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PY="$ROOT/backend/.venv/bin/python"
[ -x "$VENV_PY" ] || { echo "Run ./scripts/setup.sh first." >&2; exit 1; }
mkdir -p "$ROOT/logs"

(cd "$ROOT/backend" && "$VENV_PY" -m alembic upgrade head >/dev/null)

PIDS=()
cleanup() { echo; echo "Stopping…"; for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM

(cd "$ROOT/backend" && exec "$VENV_PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >"$ROOT/logs/api.log" 2>&1) & PIDS+=($!)
(cd "$ROOT/backend" && exec "$VENV_PY" -m app.worker >"$ROOT/logs/worker.log" 2>&1) & PIDS+=($!)
(cd "$ROOT/frontend" && exec npm run dev -- --hostname 127.0.0.1 --port 3000 >"$ROOT/logs/web.log" 2>&1) & PIDS+=($!)

echo "HireCheck is starting."
echo "  Web app   http://127.0.0.1:3000"
echo "  API docs  http://127.0.0.1:8000/docs"
echo "  Logs      $ROOT/logs"
wait
