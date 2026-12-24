#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r backend/requirements.txt

mkdir -p data uploads outbox
export PYTHONPATH="$ROOT/backend"
export PROCURA_DATABASE_URL="${PROCURA_DATABASE_URL:-sqlite:///$ROOT/data/procura.db}"
export PROCURA_CHECKPOINT_DB="${PROCURA_CHECKPOINT_DB:-$ROOT/data/checkpoints.db}"

python -m app.seed

# API
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8106 &
API_PID=$!

cleanup() {
  kill "$API_PID" 2>/dev/null || true
  if [[ -n "${UI_PID:-}" ]]; then
    kill "$UI_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# UI
if [[ ! -d frontend/node_modules ]]; then
  (cd frontend && npm install)
fi
(cd frontend && npm run dev) &
UI_PID=$!

echo "Procura API http://127.0.0.1:8106  UI http://127.0.0.1:5206"
echo "Login buyer@procura.local / password123"
wait
