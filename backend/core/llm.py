"""LLM 适配层：OpenAI 兼容接口统一调用，支持重试/降级/超时。"""

from __future__ import annotations

import asyncio
from typing import AsyncGenerator

from openai import AsyncOpenAI

from core.config import get_settings
from core.logger import get_logger

log = get_logger(__name__)

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncOpenAI(
            api_key=s.llm_api_key,
            base_url=s.llm_base_url or None,
            timeout=s.llm_timeout_seconds,
            max_retries=3,  # SDK 内置重试（指数退避）
        )
    return _client


async def chat(messages: list[dict], tools: list[dict] | None = None) -> dict:
    """非流式调用。返回 {content, tool_calls, tokens_used}。"""
    from core.runtime import get_effective_llm_model

    client = _get_client()

    kwargs: dict = {
        "model": await get_effective_llm_model(),
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    resp = await client.chat.completions.create(**kwargs)
    choice = resp.choices[0]
    return {
        "content": choice.message.content or "",
        "tool_calls": [
            {
                "id": tc.id,
                "name": tc.function.name,
                "arguments": tc.function.arguments,
            }
            for tc in (choice.message.tool_calls or [])
        ],
        "tokens_used": resp.usage.total_tokens if resp.usage else None,
    }


async def chat_stream(
    messages: list[dict], tools: list[dict] | None = None
) -> AsyncGenerator[dict, None]:
    """流式调用（支持工具调用）。yield 事件字典：

    - {"type": "delta", "text": "..."}          文本增量，边生成边输出
    - {"type": "tool_calls", "tool_calls": [...]} 本轮要求调用的工具（在 done 之前）
    - {"type": "done", "tokens_used": N}         本轮结束（N 可能为 None）
    """
    from core.runtime import get_effective_llm_model

    client = _get_client()

    kwargs: dict = {
        "model": await get_effective_llm_model(),
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    # OpenAI 兼容协议里 tool_call 是分片下发的：按 index 累积 id/name/arguments
    acc: dict[int, dict] = {}
    tokens_used: int | None = None

    stream = await client.chat.completions.create(**kwargs)
    async for event in stream:
        if getattr(event, "usage", None):
            tokens_used = event.usage.total_tokens
        if not event.choices:
            continue
        delta = event.choices[0].delta
        if delta.content:
            yield {"type": "delta", "text": delta.content}
        for tc in delta.tool_calls or []:
            slot = acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
            if tc.id:
                slot["id"] = tc.id
            if tc.function:
                if tc.function.name:
                    slot["name"] += tc.function.name
                if tc.function.arguments:
                    slot["arguments"] += tc.function.arguments

    if acc:
        yield {"type": "tool_calls", "tool_calls": [acc[i] for i in sorted(acc)]}
    yield {"type": "done", "tokens_used": tokens_used}


async def embed(texts: list[str]) -> list[list[float]]:
    """Embedding（转调 knowledge 模块的同名实现，保持入口统一）。"""
    from core.knowledge import _embed

    return await _embed(texts)
