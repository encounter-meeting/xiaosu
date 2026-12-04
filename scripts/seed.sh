#!/usr/bin/env bash
# 初始化知识库文档（上传 data/knowledge/ 中的所有文件）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
API_URL="${API_URL:-http://localhost:8000}"

echo "==> [小苏] 初始化知识库文档"

KNOWLEDGE_DIR="$ROOT_DIR/data/knowledge"
if [ ! -d "$KNOWLEDGE_DIR" ] || [ -z "$(ls -A "$KNOWLEDGE_DIR" 2>/dev/null)" ]; then
  echo "错误：$KNOWLEDGE_DIR 目录为空或不存在，请先放入知识库文档"
  exit 1
fi

COUNT=0
for file in "$KNOWLEDGE_DIR"/*; do
  if [ -f "$file" ]; then
    filename=$(basename "$file")
    echo "    上传: $filename"
    curl -sf -X POST "$API_URL/api/documents/upload" \
      -F "file=@$file" \
      -o /dev/null && echo "    ✓ $filename" || echo "    ✗ $filename 上传失败"
    COUNT=$((COUNT + 1))
  fi
done

echo "==> 完成，共上传 $COUNT 个文件"
echo "    查看索引状态：$API_URL/api/documents"
