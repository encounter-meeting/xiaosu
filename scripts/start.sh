#!/usr/bin/env bash
# 一键启动完整服务：Chroma 向量库 + FastAPI 后端 + 钉钉 IM Worker + Next.js 管理后台
# 用法：./scripts/start.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$ROOT_DIR"

if [ ! -f .env ]; then
  echo "错误：缺少 .env 文件。请先执行：cp .env.example .env，并填写 API Key / 钉钉凭据。"
  exit 1
fi

echo "==> [小苏] 构建并启动全套服务（首次约 2-4 分钟）..."
docker compose up -d --build

echo "==> 等待后端就绪（http://localhost:8000/health）..."
READY=0
for _ in $(seq 1 60); do
  if curl -sf http://localhost:8000/health >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "错误：后端 120 秒内未就绪，请执行 docker compose logs backend 排查。"
  exit 1
fi
echo "    后端已就绪"

# 知识库为空时自动灌入 data/knowledge/ 下的示例文档
DOC_COUNT=$(curl -sf http://localhost:8000/api/documents | grep -o '"id"' | wc -l | tr -d ' ')
if [ "${DOC_COUNT:-0}" = "0" ]; then
  echo "==> 知识库为空，自动导入示例文档..."
  bash "$SCRIPT_DIR/seed.sh"
fi

echo ""
echo "==> [小苏] 启动完成"
echo "    管理后台:  http://localhost:3000"
echo "    API 文档:  http://localhost:8000/docs"
echo "    Chroma:    http://localhost:8001"
echo "    IM Worker: 已随 compose 启动（钉钉 Stream 长连接）"
echo "    停止服务:  docker compose down"
