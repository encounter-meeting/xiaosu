"""数据库存取层：文档、会话、消息、幂等事件。"""

from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator

import aiosqlite

from core.config import get_settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return str(uuid.uuid4())


@asynccontextmanager
async def get_conn() -> AsyncGenerator[aiosqlite.Connection, None]:
    # 每次调用时读取 settings，确保测试中 monkeypatch 的 DATABASE_PATH 生效
    async with aiosqlite.connect(str(get_settings().db_path)) as conn:
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON")
        yield conn


# ── 文档 ──────────────────────────────────────────────────

async def upsert_document(filename: str, sha256: str, mime: str, size: int) -> dict:
    """创建或获取文档记录，返回 document 行。"""
    now = _now()
    doc_id = _new_id()
    async with get_conn() as conn:
        row = await conn.execute_fetchall(
            "SELECT * FROM documents WHERE filename = ?", (filename,)
        )
        if row:
            await conn.execute(
                "UPDATE documents SET sha256=?, mime_type=?, size_bytes=?, updated_at=?, status='pending', error=NULL WHERE filename=?",
                (sha256, mime, size, now, filename),
            )
            await conn.commit()
            # 重新读取，返回更新后的行
            rows = await conn.execute_fetchall(
                "SELECT * FROM documents WHERE filename = ?", (filename,)
            )
            return dict(rows[0])
        await conn.execute(
            "INSERT INTO documents(id,filename,sha256,mime_type,size_bytes,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,'pending',?,?)",
            (doc_id, filename, sha256, mime, size, now, now),
        )
        await conn.commit()
        rows = await conn.execute_fetchall("SELECT * FROM documents WHERE id=?", (doc_id,))
        return dict(rows[0])


async def set_document_status(doc_id: str, status: str, error: str | None = None, chunk_count: int | None = None) -> None:
    async with get_conn() as conn:
        if chunk_count is not None:
            await conn.execute(
                "UPDATE documents SET status=?, error=?, chunk_count=?, updated_at=? WHERE id=?",
                (status, error, chunk_count, _now(), doc_id),
            )
        else:
            await conn.execute(
                "UPDATE documents SET status=?, error=?, updated_at=? WHERE id=?",
                (status, error, _now(), doc_id),
            )
        await conn.commit()


async def list_documents() -> list[dict]:
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT * FROM documents ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]


async def get_document_by_id(doc_id: str) -> dict | None:
    async with get_conn() as conn:
        rows = await conn.execute_fetchall("SELECT * FROM documents WHERE id=?", (doc_id,))
        return dict(rows[0]) if rows else None


async def delete_document(doc_id: str) -> None:
    async with get_conn() as conn:
        await conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        await conn.commit()


# ── 会话 & 消息 ───────────────────────────────────────────

async def get_or_create_conversation(channel: str, user_id: str, conversation_id: str) -> str:
    """返回内部 conversation UUID。"""
    now = _now()
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT id FROM conversations WHERE channel=? AND user_id=? AND conversation_id=?",
            (channel, user_id, conversation_id),
        )
        if rows:
            return str(rows[0]["id"])
        new_id = _new_id()
        await conn.execute(
            "INSERT INTO conversations(id,channel,user_id,conversation_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?)",
            (new_id, channel, user_id, conversation_id, now, now),
        )
        await conn.commit()
        return new_id


async def get_recent_messages(conv_id: str, limit: int = 20) -> list[dict]:
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at DESC LIMIT ?",
            (conv_id, limit),
        )
        return list(reversed([dict(r) for r in rows]))


async def add_message(
    conv_id: str,
    role: str,
    content: str,
    status: str = "ok",
    request_id: str | None = None,
    tool_calls: list | None = None,
    citations: list | None = None,
    tokens_used: int | None = None,
    latency_ms: int | None = None,
    error_code: str | None = None,
) -> str:
    msg_id = _new_id()
    async with get_conn() as conn:
        await conn.execute(
            "INSERT INTO messages(id,conversation_id,role,content,status,request_id,"
            "tool_calls,citations,tokens_used,latency_ms,error_code,created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                msg_id, conv_id, role, content, status, request_id,
                json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None,
                json.dumps(citations, ensure_ascii=False) if citations else None,
                tokens_used, latency_ms, error_code, _now(),
            ),
        )
        await conn.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?", (_now(), conv_id)
        )
        await conn.commit()
    return msg_id


# ── 对话日志（后台用） ─────────────────────────────────────

async def get_conversation_logs(limit: int = 100, offset: int = 0) -> list[dict]:
    """后台对话日志：每条记录 = 一次提问 + 对应回答（含工具调用/引用/Token）。"""
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            """
            SELECT m.*, c.channel, c.user_id, c.conversation_id as im_conv_id
            FROM messages m
            JOIN conversations c ON c.id = m.conversation_id
            WHERE m.role = 'user'
            ORDER BY m.created_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        logs: list[dict] = []
        for row in rows:
            item = dict(row)
            replies = await conn.execute_fetchall(
                """
                SELECT content, status, tool_calls, citations, tokens_used, latency_ms, error_code
                FROM messages
                WHERE conversation_id = ? AND role = 'assistant' AND created_at >= ?
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (item["conversation_id"], item["created_at"]),
            )
            reply = dict(replies[0]) if replies else {}
            # 把回答侧的字段并到同一条日志里，后台一屏即可看到"谁问的、问什么、答什么、调了什么工具"
            item["answer"] = reply.get("content")
            item["status"] = reply.get("status") or item.get("status")
            item["tool_calls"] = reply.get("tool_calls")
            item["citations"] = reply.get("citations")
            item["tokens_used"] = reply.get("tokens_used")
            item["latency_ms"] = reply.get("latency_ms")
            item["error_code"] = reply.get("error_code")
            logs.append(item)
        return logs


# ── 运行时设置（数据库覆盖 .env） ────────────────────────

async def get_setting(key: str) -> str | None:
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT value FROM settings WHERE key=?", (key,)
        )
        return str(rows[0]["value"]) if rows else None


async def set_setting(key: str, value: str) -> None:
    async with get_conn() as conn:
        await conn.execute(
            "INSERT INTO settings(key,value,updated_at) VALUES(?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, value, _now()),
        )
        await conn.commit()


async def get_last_im_event_at() -> str | None:
    """最近一次 IM 事件时间，后台用它展示「IM 是否在线」。"""
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT MAX(processed_at) AS last FROM processed_events"
        )
        value = rows[0]["last"] if rows else None
        return str(value) if value else None


# ── 幂等事件 ──────────────────────────────────────────────

async def is_event_processed(event_id: str) -> bool:
    async with get_conn() as conn:
        rows = await conn.execute_fetchall(
            "SELECT 1 FROM processed_events WHERE event_id=?", (event_id,)
        )
        return len(rows) > 0


async def mark_event_processed(event_id: str, channel: str) -> None:
    async with get_conn() as conn:
        try:
            await conn.execute(
                "INSERT OR IGNORE INTO processed_events(event_id,channel,processed_at) VALUES(?,?,?)",
                (event_id, channel, _now()),
            )
            await conn.commit()
        except Exception:
            pass  # 重复插入忽略
