#!/usr/bin/env bash
# 停止全部服务：./scripts/stop.sh
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
docker compose -f "$ROOT_DIR/docker-compose.yml" down
echo "==> 已停止全部服务"
