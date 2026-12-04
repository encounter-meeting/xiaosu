"""钉钉 IM Worker：Stream 模式（WebSocket 长连接，免公网）。

运行方式：
  uv run python -m im_worker
  或通过 docker-compose 以独立服务运行。
"""

from __future__ import annotations

import asyncio
import logging
import uuid

import dingtalk_stream
# The DingTalk SDK accesses this lazily loaded submodule as an attribute.
import websockets.exceptions  # noqa: F401
from dingtalk_stream import AckMessage

from core.config import get_settings
from core.logger import get_logger, setup_logging
from db import repos
from db.init import init_db

log = get_logger(__name__)

CHANNEL = "dingtalk"


class DingTalkLogFilter(logging.Filter):
    """避免 SDK 输出连接票据，并修正其格式错误的异常日志参数。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "dingtalk_stream.client" and record.msg == "endpoint is %s":
            if isinstance(record.args, dict):
                connection = record.args
            else:
                connection = record.args[0] if record.args else {}
            safe_connection = dict(connection) if isinstance(connection, dict) else {}
            if "ticket" in safe_connection:
                safe_connection["ticket"] = "[REDACTED]"
            record.args = (safe_connection,)
        elif record.name == "dingtalk_stream.client" and record.msg == "unknown exception":
            error = record.args[-1] if record.args else "unknown exception"
            record.msg = "unknown exception: %s"
            record.args = (error,)
        return True


def _callback_message_id(callback: dingtalk_stream.CallbackMessage) -> str:
    return callback.headers.message_id or str(uuid.uuid4())


class XiaosuChatbotHandler(dingtalk_stream.ChatbotHandler):
    """处理用户在钉钉发给小苏的消息。"""

    async def process(self, callback: dingtalk_stream.CallbackMessage):
        incoming = dingtalk_stream.ChatbotMessage.from_dict(callback.data)
        user_text = (incoming.text.content or "").strip()

        # 移除 @ 机器人的前缀（群聊中会附带 @小苏）
        if user_text.startswith("@"):
            user_text = " ".join(user_text.split()[1:]).strip()

        if not user_text:
            self.reply_text("你好！我是小苏，有什么可以帮你的吗？", incoming)
            return AckMessage.STATUS_OK, "OK"

        user_id = incoming.sender_staff_id or incoming.sender_id or "unknown"
        conversation_id = incoming.conversation_id or "default"

        log.info(
            "im.message_received",
            user_id=user_id,
            conv_id=conversation_id,
            text_len=len(user_text),
        )

        # 幂等去重（钉钉可能重复推送）
        message_id = _callback_message_id(callback)
        if await repos.is_event_processed(message_id):
            log.info("im.duplicate_skipped", message_id=message_id)
            return AckMessage.STATUS_OK, "OK"
        await repos.mark_event_processed(message_id, CHANNEL)

        # 先回一条"正在查询"，避免用户等待时无响应
        self.reply_text("⏳ 正在为你查询，请稍候...", incoming)

        request_id = str(uuid.uuid4())
        start_time = asyncio.get_event_loop().time()

        try:
            # 获取/创建会话（三要素隔离）
            conv_db_id = await repos.get_or_create_conversation(
                channel=CHANNEL,
                user_id=user_id,
                conversation_id=conversation_id,
            )

            # 注意：用户消息在 Agent 完成后统一入库（run_agent 会从历史中读取，
            # 若提前入库会导致 LLM 看到同一条消息两次）

            # 运行 Agent（收集完整回答）
            from core.agent import run_agent

            full_text = ""
            citations: list[dict] = []
            tool_calls: list[dict] = []
            status = "ok"
            tokens_used = None

            async for chunk in run_agent(
                conv_id=conv_db_id,
                user_message=user_text,
                request_id=request_id,
            ):
                if isinstance(chunk, dict):
                    citations = chunk.get("citations", [])
                    tool_calls = chunk.get("tool_calls", [])
                    status = chunk.get("status", "ok")
                    tokens_used = chunk.get("tokens_used")
                else:
                    full_text += chunk

            latency_ms = int((asyncio.get_event_loop().time() - start_time) * 1000)

            # 格式化回复（Markdown + 引用来源）
            reply = _format_reply(full_text, citations)

            # 记录消息（用户 + 助手，在 Agent 完成后统一写入）
            await repos.add_message(
                conv_db_id, "user", user_text, request_id=request_id
            )
            await repos.add_message(
                conv_db_id,
                "assistant",
                full_text,
                status=status,
                request_id=request_id,
                tool_calls=tool_calls,
                citations=citations,
                tokens_used=tokens_used,
                latency_ms=latency_ms,
            )

            self.reply_markdown("小苏回复", reply, incoming)
            log.info("im.replied", request_id=request_id, latency_ms=latency_ms)

        except asyncio.TimeoutError:
            log.error("im.timeout", request_id=request_id)
            self.reply_text(
                "⚠️ 处理超时，请稍后重试。如果问题持续，请联系管理员。", incoming
            )
        except Exception as e:
            log.error("im.error", error=str(e), request_id=request_id)
            self.reply_text(
                "⚠️ 服务暂时不可用，请稍后重试。如果问题持续，请联系管理员。", incoming
            )

        return AckMessage.STATUS_OK, "OK"


def register_handlers(client: dingtalk_stream.DingTalkStreamClient) -> None:
    """将机器人聊天消息路由到 SDK 的 callback handler。"""
    client.register_callback_handler(
        dingtalk_stream.ChatbotMessage.TOPIC,
        XiaosuChatbotHandler(),
    )


def _format_reply(text: str, citations: list[dict]) -> str:
    """拼装最终回复：正文 + 引用来源。"""
    if not citations:
        return text

    sources_text = "\n".join(
        f"- 📄 {c['source']}"
        for c in citations[:3]  # 最多展示 3 条来源
    )
    return f"{text}\n\n---\n**参考来源：**\n{sources_text}"


async def _async_init() -> Settings:
    """只做异步初始化部分。"""
    settings = get_settings()
    setup_logging(settings.log_dir, settings.log_level)

    if not settings.dingtalk_client_id or not settings.dingtalk_client_secret:
        log.error(
            "im_worker.config_missing",
            message="请配置 DINGTALK_CLIENT_ID 和 DINGTALK_CLIENT_SECRET",
        )
        raise SystemExit(1)

    await init_db()
    return settings


if __name__ == "__main__":
    settings = asyncio.run(_async_init())
    log.info("im_worker.starting", platform=settings.im_platform)

    credential = dingtalk_stream.Credential(
        settings.dingtalk_client_id,
        settings.dingtalk_client_secret,
    )
    client = dingtalk_stream.DingTalkStreamClient(credential)
    client.logger.addFilter(DingTalkLogFilter())
    register_handlers(client)

    log.info("im_worker.stream_starting")
    client.start_forever()  # 阻塞：内部管理自己的事件循环
