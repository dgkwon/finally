#!/usr/bin/env bash
# Start FinAlly in Docker (macOS/Linux). Idempotent: safe to run repeatedly.
# Usage: scripts/start_mac.sh [--build] [--no-open]
set -euo pipefail
# Git Bash on Windows would rewrite /app/db paths in docker arguments; no effect elsewhere.
export MSYS_NO_PATHCONV=1

IMAGE=finally
CONTAINER=finally
VOLUME=finally-data
URL=http://localhost:8000

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BUILD=0
OPEN=1
for arg in "$@"; do
  case "$arg" in
    --build) BUILD=1 ;;
    --no-open) OPEN=0 ;;
    -h|--help) echo "Usage: $0 [--build] [--no-open]"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

command -v docker >/dev/null 2>&1 || { echo "Error: docker is not installed." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Error: Docker is not running. Start Docker and retry." >&2; exit 1; }

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example."
  echo "WARNING: set OPENROUTER_API_KEY in .env to enable AI chat; until then chat replies in degraded mode."
fi

if [ "$BUILD" -eq 1 ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building image '$IMAGE'..."
  docker build -t "$IMAGE" .
fi

# Replace any existing container (running or stopped); the volume keeps the data.
if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Removing existing container '$CONTAINER'..."
  docker rm -f "$CONTAINER" >/dev/null
fi

docker run -d \
  --name "$CONTAINER" \
  -v "$VOLUME":/app/db \
  -p 127.0.0.1:8000:8000 \
  --env-file .env \
  -e DB_PATH=/app/db/finally.db \
  "$IMAGE" >/dev/null

echo -n "Waiting for FinAlly to start"
for _ in $(seq 1 60); do
  if curl -fsS --max-time 3 "http://127.0.0.1:8000/api/health" >/dev/null 2>&1; then
    echo
    echo "FinAlly is running at $URL"
    if [ "$OPEN" -eq 1 ]; then
      if command -v open >/dev/null 2>&1; then open "$URL"
      elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
      fi
    fi
    exit 0
  fi
  echo -n "."
  sleep 1
done
echo
echo "FinAlly did not become healthy in 60s. Logs: docker logs $CONTAINER" >&2
exit 1
