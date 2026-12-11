#!/usr/bin/env bash
# Start FinAlly in Docker (macOS/Linux). Idempotent. Usage: scripts/start_mac.sh [--build] [--no-open]
set -euo pipefail

IMAGE=finally
CONTAINER=finally
VOLUME=finally-data
PORT=8000
URL="http://localhost:${PORT}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BUILD=0
OPEN=1
for arg in "$@"; do
  case "$arg" in
    --build) BUILD=1 ;;
    --no-open) OPEN=0 ;;
    *) echo "Unknown option: $arg (use --build, --no-open)" >&2; exit 2 ;;
  esac
done

command -v docker >/dev/null || { echo "Docker is not installed or not on PATH." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop and retry." >&2; exit 1; }

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example."
  echo "WARNING: chat stays in its degraded mode until OPENROUTER_API_KEY is set in .env"
  echo "         (or set LLM_MOCK=true for mock replies)."
fi

if [ "$BUILD" = 1 ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building image '$IMAGE'..."
  docker build -t "$IMAGE" .
fi

# Replace any existing container (running or stopped); the volume keeps the data.
if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  docker rm -f "$CONTAINER" >/dev/null
fi

docker run -d --name "$CONTAINER" \
  -v "$VOLUME:/app/db" \
  -p "127.0.0.1:${PORT}:8000" \
  --env-file .env \
  "$IMAGE" >/dev/null

printf "Waiting for FinAlly to start"
for _ in $(seq 1 30); do
  if curl -fs "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    echo " ready."
    break
  fi
  printf "."
  sleep 1
done

echo "FinAlly is running at $URL"
if [ "$OPEN" = 1 ]; then
  if command -v open >/dev/null; then open "$URL"
  elif command -v xdg-open >/dev/null; then xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi
