#!/usr/bin/env bash
# Convenience launcher for the Hamyar FastAPI backend.
# Usage:  bash run.sh           # uses the venv python if present
#         PYTHON=python3 bash run.sh
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
# Prefer the sandbox venv if it exists (has fastapi/uvicorn installed).
if [ -x /home/z/.venv/bin/python3 ]; then PYTHON=/home/z/.venv/bin/python3; fi

# Load .env into the environment (simple, no extra deps).
if [ -f .env ]; then
  set -a; . ./.env; set +a
fi

# First-run: make sure deps + DB + seed exist.
if ! "$PYTHON" -c "import fastapi, uvicorn" 2>/dev/null; then
  echo "Installing dependencies..."
  "$PYTHON" -m pip install -r requirements.txt
fi
"$PYTHON" -c "import sys; sys.path.insert(0,'.'); from app.db import init_db; init_db()"

# Seed if the DB looks empty (no users).
COUNT=$("$PYTHON" -c "import sys; sys.path.insert(0,'.'); from app.db import db_conn; c=db_conn().__enter__(); n=c.execute('SELECT COUNT(*) FROM \"User\"').fetchone()[0]; print(n)" 2>/dev/null || echo 0)
if [ "$COUNT" = "0" ]; then
  echo "Seeding demo data..."
  "$PYTHON" scripts/seed.py
  "$PYTHON" scripts/gen_licenses.py
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"
echo "Starting Hamyar FastAPI on http://$HOST:$PORT  (docs: /docs, test client: /)"
exec "$PYTHON" -m uvicorn app.main:app --host "$HOST" --port "$PORT"
