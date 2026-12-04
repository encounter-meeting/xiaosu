#!/usr/bin/env bash
# 部署：用 Docker Compose 构建并以常驻方式启动全部服务
# 用法：./scripts/deploy.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$ROOT_DIR"

if [ ! -f .env ]; then
  echo "错误：缺少 .env 文件。请先执行：cp .env.example .env，并填写配置。"
  exit 1
fi

echo "==> 构建并启动服务（Chroma / 后端 / IM Worker / 前端）..."
docker compose up -d --build

echo ""
docker compose ps
echo ""
echo "==> 部署完成"
echo "    管理后台: http://localhost:3000"
echo "    API 文档: http://localhost:8000/docs"
echo "    查看日志: docker compose logs -f backend"
echo "    停止服务: docker compose down"
