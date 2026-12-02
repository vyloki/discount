#!/usr/bin/env bash

# File: start.sh
# Purpose: Start both FastAPI backend and Next.js frontend together

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

# Cleanup background processes on exit (Ctrl+C)
cleanup() {
    echo ""
    echo "Shutting down servers..."
    kill $(jobs -p) 2>/dev/null || true
    exit 0
}
trap cleanup SIGINT SIGTERM EXIT

# Determine uvicorn path
if [ -x "/opt/anaconda3/envs/dealbot/bin/uvicorn" ]; then
    UVICORN_BIN="/opt/anaconda3/envs/dealbot/bin/uvicorn"
elif [ -x "$PROJECT_ROOT/.venv/bin/uvicorn" ]; then
    UVICORN_BIN="$PROJECT_ROOT/.venv/bin/uvicorn"
elif command -v uvicorn >/dev/null 2>&1; then
    UVICORN_BIN="uvicorn"
else
    echo "Error: uvicorn not found in dealbot conda env, .venv, or PATH."
    exit 1
fi

echo "========================================="
echo "  Discount Hunter - Full Stack Runner    "
echo "========================================="
echo "Backend:  http://localhost:8000"
echo "Frontend: http://localhost:3000"
echo "Press Ctrl+C at any time to stop both."
echo "========================================="

# 1. Start Backend (FastAPI)
echo "Starting Backend..."
PYTHONPATH="$PROJECT_ROOT" "$UVICORN_BIN" backend.main:app --reload --port 8000 &

# 2. Start Frontend (Next.js)
echo "Starting Frontend..."
(cd "$PROJECT_ROOT/frontend" && npm run dev) &

# Wait for both processes
wait
