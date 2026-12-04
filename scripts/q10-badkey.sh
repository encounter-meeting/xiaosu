#!/usr/bin/env bash
# Q10 error-fallback drill: switch IM Worker to an invalid LLM key (does NOT touch .env)
#   ./scripts/q10-badkey.sh start   -> send a DingTalk message, expect "service temporarily unavailable"
#   ./scripts/q10-badkey.sh stop    -> restore the real key
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
ACTION="${1:-start}"

cd "$ROOT_DIR"

case "$ACTION" in
  start)
    docker compose -f docker-compose.yml -f docker-compose.q10.yml up -d --no-deps im-worker
    echo "[Q10] IM Worker now uses an INVALID LLM key."
    echo "[Q10] Send any message in DingTalk: it should reply 'service temporarily unavailable' quickly."
    echo "[Q10] Restore with: ./scripts/q10-badkey.sh stop"
    ;;
  stop)
    docker compose up -d --no-deps im-worker
    echo "[Q10] Real key restored, IM Worker recreated."
    ;;
  *)
    echo "usage: $0 {start|stop}"
    exit 1
    ;;
esac
