"""聊天接口：Web 调试页用，支持 SSE 流式输出。"""

from __future__ import annotations

import json
import time
import uuid
from typing import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.logger import get_logger
from db import repos

router = APIRouter(prefix="/api/chat", tags=["chat"])
log = get_logger(__name__)


class ChatRequest(BaseModel):
    message: str
    session_id: str = "web-default"
    user_id: str = "admin"


@router.post("/stream")
async def chat_stream(req: ChatRequest):
    """流式对话（Web 调试页）。SSE 格式：data: {text}\\n\\n"""
    from core.agent import run_agent

    conv_id = await repos.get_or_create_conversation(
        channel="web",
        user_id=req.user_id,
        conversation_id=req.session_id,
    )

    request_id = str(uuid.uuid4())

    async def generate() -> AsyncGenerator[str, None]:
        start = time.monotonic()
        full_text = ""
        status = "ok"
        citations = []
        tool_calls = []
        tokens_used = None

        try:
            async for chunk in run_agent(
                conv_id=conv_id,
                user_message=req.message,
                request_id=request_id,
            ):
                if isinstance(chunk, dict):
                    # 最后一个 chunk 是 metadata
                    citations = chunk.get("citations", [])
                    tool_calls = chunk.get("tool_calls", [])
                    status = chunk.get("status", "ok")
                    tokens_used = chunk.get("tokens_used")
                else:
                    full_text += chunk
                    yield f"data: {chunk}\n\n"
        except Exception as e:
            log.error("chat.error", error=str(e), request_id=request_id)
            status = "error"
            yield "data: [服务暂时不可用，请稍后重试]\n\n"

        # 记录消息
        latency = int((time.monotonic() - start) * 1000)
        await repos.add_message(
            conv_id, "user", req.message, request_id=request_id
        )
        await repos.add_message(
            conv_id, "assistant", full_text,
            status=status,
            request_id=request_id,
            tool_calls=tool_calls,
            citations=citations,
            tokens_used=tokens_used,
            latency_ms=latency,
        )
        # 把引用/耗时/Token 作为最后一条 meta 帧下发，供前端渲染引用卡片
        meta = {
            "type": "meta",
            "citations": citations,
            "tool_calls": tool_calls,
            "status": status,
            "tokens_used": tokens_used,
            "latency_ms": latency,
        }
        yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
