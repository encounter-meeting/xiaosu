"""SQLite 建表 DDL。WAL 模式 + 外键约束。"""

PRAGMAS = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
"""

SCHEMA = """
-- 文档主表（逻辑实体）
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,          -- UUID
    filename    TEXT NOT NULL UNIQUE,      -- 原始文件名（增量更新的唯一键）
    sha256      TEXT NOT NULL,
    mime_type   TEXT NOT NULL,
    size_bytes  INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending/indexed/failed/deleting
    error       TEXT,
    chunk_count INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- 文档版本表（原子切换：staging -> active -> retired）
CREATE TABLE IF NOT EXISTS document_versions (
    id          TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    version_no  INTEGER NOT NULL,
    status      TEXT NOT NULL DEFAULT 'staging',  -- staging/active/retired/failed
    chunk_count INTEGER DEFAULT 0,
    error       TEXT,
    created_at  TEXT NOT NULL,
    UNIQUE (document_id, version_no)
);

-- 会话表（三要素隔离）
CREATE TABLE IF NOT EXISTS conversations (
    id              TEXT PRIMARY KEY,
    channel         TEXT NOT NULL,          -- dingtalk / web
    user_id         TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (channel, user_id, conversation_id)
);

-- 消息表
CREATE TABLE IF NOT EXISTS messages (
    id              TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL,          -- user / assistant / tool
    content         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'ok',  -- ok / rejected / error
    request_id      TEXT,
    tool_calls      TEXT,                   -- JSON array
    citations       TEXT,                   -- JSON array
    tokens_used     INTEGER,                -- NULL 表示供应商未返回
    latency_ms      INTEGER,
    error_code      TEXT,
    created_at      TEXT NOT NULL
);

-- IM 事件幂等表（防重复投递）
CREATE TABLE IF NOT EXISTS processed_events (
    event_id    TEXT PRIMARY KEY,           -- 平台消息唯一 ID
    channel     TEXT NOT NULL,
    processed_at TEXT NOT NULL
);

-- 运行时设置表
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- 索引
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at);
CREATE INDEX IF NOT EXISTS idx_versions_doc ON document_versions(document_id);
CREATE INDEX IF NOT EXISTS idx_events_channel ON processed_events(channel, processed_at);
"""
