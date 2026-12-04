#!/usr/bin/env bash
# 运行后端自动化测试（不需要真实 API Key，使用 Mock LLM）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"

echo "==> [小苏] 运行测试"

cd "$ROOT_DIR/backend"

# 使用虚拟环境中的 pytest
if [ -d ".venv" ]; then
  uv run pytest tests/ -v
else
  echo "错误：未找到 .venv，请先运行 scripts/start.sh 初始化依赖"
  exit 1
fi
