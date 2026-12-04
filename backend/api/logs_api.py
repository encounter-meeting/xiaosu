"""对话日志 API：供 Web 管理后台展示。"""

from __future__ import annotations

from fastapi import APIRouter

from db import repos

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("")
async def list_logs(limit: int = 100, offset: int = 0):
    """返回对话日志列表（按时间倒序）。"""
    rows = await repos.get_conversation_logs(limit=limit, offset=offset)
    return {"logs": rows, "count": len(rows)}
