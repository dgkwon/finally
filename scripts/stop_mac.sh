#!/usr/bin/env bash
# Stop FinAlly (macOS/Linux). Idempotent. Keeps the finally-data volume, so data persists.
set -euo pipefail
# Git Bash on Windows would rewrite /app/db paths in docker arguments; no effect elsewhere.
export MSYS_NO_PATHCONV=1

CONTAINER=finally

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  docker rm -f "$CONTAINER" >/dev/null
  echo "FinAlly stopped. Data is kept in the 'finally-data' volume."
else
  echo "FinAlly is not running."
fi
