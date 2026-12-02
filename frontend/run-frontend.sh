#!/usr/bin/env bash
set -euo pipefail

# run-frontend.sh
# Usage: bash run-frontend.sh [dev|prod]
# - dev: runs `npm run dev` if npm available, otherwise builds and runs Docker image (production mode)
# - prod: builds and serves production (`npm run build && npm run start`) or uses Docker

MODE=${1:-dev}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "run-frontend.sh: mode=$MODE"

if command -v npm >/dev/null 2>&1; then
  echo "Found npm, running locally in $MODE mode..."
  cd "$SCRIPT_DIR"
  if [ "$MODE" = "dev" ]; then
    npm ci
    npm run dev
  else
    npm ci
    npm run build
    npm run start
  fi
  exit 0
fi

if command -v docker >/dev/null 2>&1; then
  echo "npm not found. Using Docker to build and run the frontend image."
  # Build Docker image from repo root so Dockerfile context is correct
  docker build -t discount-hunter-frontend -f "$SCRIPT_DIR/Dockerfile" "$REPO_ROOT"
  echo "Starting container on port 3000 (map to host with -p 3000:3000)"
  # Run container (production start). Allow overriding NEXT_PUBLIC_API_URL via env.
  docker run --rm -p 3000:3000 \
    -e NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-http://localhost:8000/api}" \
    discount-hunter-frontend
  exit 0
fi

echo "Neither npm nor Docker found on PATH. Please install Node.js (npm) or Docker Desktop."
echo "macOS: install Node via Homebrew: 'brew install node' or via nvm: 'nvm install 20'"
echo "Or install Docker Desktop: https://www.docker.com/products/docker-desktop"
exit 2
