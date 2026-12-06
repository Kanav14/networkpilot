#!/usr/bin/env bash
# Starts Ollama (if needed), the backend and the frontend, all bound to localhost.
set -euo pipefail
cd "$(dirname "$0")"
export NEXT_TELEMETRY_DISABLED=1
command -v ollama >/dev/null || echo "Ollama not found. Install it with: brew install ollama"
curl -s localhost:11434 >/dev/null || { echo "Starting Ollama..."; brew services start ollama >/dev/null 2>&1 || true; }
( cd backend && source .venv/bin/activate && exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log ) &
BACK=$!
( cd frontend && exec npm run dev -- -H localhost ) &
FRONT=$!
trap 'kill $BACK $FRONT 2>/dev/null' INT TERM EXIT
echo "NetworkPilot: http://localhost:3000   (Ctrl+C stops everything)"
wait
