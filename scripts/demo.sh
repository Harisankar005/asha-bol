#!/usr/bin/env bash
set -euo pipefail

# One-command ASHA Bol startup helper.
# Prefers Docker Compose if a Docker daemon is reachable; otherwise starts local uvicorn.

PORT="${PORT:-3000}"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "Starting ASHA Bol via Docker Compose..."
  docker compose up -d --build
  echo "ASHA Bol is running at: http://localhost:${PORT}"
  exit 0
fi

echo "Docker daemon not reachable; starting ASHA Bol locally via uvicorn..."
if [[ -x ".venv/Scripts/python.exe" ]]; then
  PYTHON_BIN=".venv/Scripts/python.exe"
elif [[ -x ".venv/bin/python" ]]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

echo "ASHA Bol is starting at: http://localhost:${PORT}"
exec "${PYTHON_BIN}" -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
