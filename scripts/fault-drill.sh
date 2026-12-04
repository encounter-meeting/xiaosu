#!/usr/bin/env bash
# 故障演练：把 IM Worker 的 LLM Key 临时替换为无效值（不改 .env），验证错误兜底
#   ./scripts/fault-drill.sh start   -> 发一条消息，应立刻收到「服务暂时不可用」
#   ./scripts/fault-drill.sh stop    -> 恢复正常 Key
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
ACTION="${1:-start}"

cd "$ROOT_DIR"

case "$ACTION" in
  start)
    docker compose -f docker-compose.yml -f docker-compose.fault-drill.yml up -d --no-deps im-worker
    echo "[drill] IM Worker 已切到无效 Key。"
    echo "[drill] 现在发一条消息，应立刻收到「服务暂时不可用」，而不是一直转圈。"
    echo "[drill] 恢复：./scripts/fault-drill.sh stop"
    ;;
  stop)
    docker compose up -d --no-deps im-worker
    echo "[drill] 已恢复真实 Key，IM Worker 已重建。"
    ;;
  *)
    echo "usage: $0 {start|stop}"
    exit 1
    ;;
esac
