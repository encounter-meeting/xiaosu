"""Mock LLM 测试：验证 Agent 工具调用循环 + 流式输出（不依赖真实 API Key）。"""

import json
import pytest
from unittest.mock import AsyncMock, patch


# ── 辅助：内存 SQLite，不污染真实数据库 ──────────────────

@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    """每个测试用临时数据库。"""
    db_file = str(tmp_path / "test.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    # 重置 lru_cache
    from core.config import get_settings
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
async def init_test_db(use_temp_db):
    """初始化测试数据库表。"""
    from db.init import init_db
    await init_db()


def make_mock_stream(rounds: list[dict]):
    """构造 mock 的 chat_stream：按轮次 yield delta / tool_calls / done。

    rounds 每项形如 {"content": "...", "tool_calls": [...], "tokens_used": 50}。
    """

    async def mock_stream(messages, tools=None):
        index = min(make_mock_stream.cursor[0], len(rounds) - 1)
        make_mock_stream.cursor[0] += 1
        item = rounds[index]
        content = item.get("content") or ""
        if content:
            # 故意拆成两段，验证 Agent 是把增量透传而不是整块吐出
            mid = max(1, len(content) // 2)
            yield {"type": "delta", "text": content[:mid]}
            yield {"type": "delta", "text": content[mid:]}
        if item.get("tool_calls"):
            yield {"type": "tool_calls", "tool_calls": item["tool_calls"]}
        yield {"type": "done", "tokens_used": item.get("tokens_used")}

    make_mock_stream.cursor = [0]
    return mock_stream


# ── 测试 1：LLM 返回工具调用时，Agent 正确执行工具 ────────

@pytest.mark.asyncio
async def test_agent_executes_tool_when_llm_requests_it():
    """Mock LLM 返回 get_employee 工具调用，Agent 应执行该工具并追加 tool 消息。"""
    from db import repos

    conv_id = await repos.get_or_create_conversation("web", "test_user", "sess_001")

    rounds = [
        {
            "content": "",
            "tool_calls": [
                {
                    "id": "call_abc123",
                    "name": "get_employee",
                    "arguments": json.dumps({"employee_id": "001"}),
                }
            ],
            "tokens_used": 50,
        },
        {"content": "员工 001 张三在研发部，职级 P5。", "tool_calls": [], "tokens_used": 80},
    ]
    mock_tool_result = json.dumps(
        {"id": "001", "name": "张三", "dept": "研发部", "level": "P5"},
        ensure_ascii=False,
    )

    with (
        patch("core.agent.chat_stream", new=make_mock_stream(rounds)),
        patch("core.agent.execute_tool", new=AsyncMock(return_value=mock_tool_result)),
    ):
        from core.agent import run_agent

        chunks = []
        metadata = {}
        async for item in run_agent(conv_id, "员工001是哪个部门的？", "req_test_001"):
            if isinstance(item, dict):
                metadata = item
            else:
                chunks.append(item)

    final_text = "".join(chunks)

    assert "研发部" in final_text
    assert metadata.get("tool_calls")
    assert metadata["tool_calls"][0]["name"] == "get_employee"
    assert metadata["tokens_used"] == 130  # 两轮 token 累加


# ── 测试 2：知识库有结果时，Agent 返回带引用（含 chunk_id）的回答 ──

@pytest.mark.asyncio
async def test_agent_returns_citations_from_knowledge():
    """Mock LLM 调用 search_knowledge，Agent 正确收集 citations（含 chunk_id）。"""
    from db import repos

    conv_id = await repos.get_or_create_conversation("web", "test_user2", "sess_002")

    search_result = json.dumps(
        {
            "found": True,
            "results": [
                {
                    "chunk_id": "chunk_0001",
                    "doc_id": "doc_0001",
                    "filename": "员工手册.md",
                    "locator": "第一章 年假制度 · 第1段",
                    "text": "员工入职满一年享有5天年假。",
                    "source": "员工手册.md · 第一章 年假制度 · 第1段",
                    "similarity": 0.88,
                }
            ],
        },
        ensure_ascii=False,
    )

    rounds = [
        {
            "content": "",
            "tool_calls": [
                {
                    "id": "call_rag_01",
                    "name": "search_knowledge",
                    "arguments": json.dumps({"query": "年假天数"}),
                }
            ],
            "tokens_used": 40,
        },
        {
            "content": "根据员工手册，入职满一年享有5天年假。[来源：员工手册.md·年假制度·第1段]",
            "tool_calls": [],
            "tokens_used": 70,
        },
    ]

    with (
        patch("core.agent.chat_stream", new=make_mock_stream(rounds)),
        patch("core.agent.execute_tool", new=AsyncMock(return_value=search_result)),
    ):
        from core.agent import run_agent

        chunks = []
        metadata = {}
        async for item in run_agent(conv_id, "年假有几天？", "req_test_002"):
            if isinstance(item, dict):
                metadata = item
            else:
                chunks.append(item)

    assert "5天" in "".join(chunks)
    assert len(metadata.get("citations", [])) >= 1
    citation = metadata["citations"][0]
    assert citation["chunk_id"] == "chunk_0001"
    assert "员工手册.md" in citation["source"]


# ── 测试 3：工具调用出错时，Agent 有兜底回答 ──────────────

@pytest.mark.asyncio
async def test_agent_handles_tool_error_gracefully():
    """工具执行抛出异常时，Agent 不崩溃，返回友好提示。"""
    from db import repos

    conv_id = await repos.get_or_create_conversation("web", "test_user3", "sess_003")

    rounds = [
        {
            "content": "",
            "tool_calls": [
                {
                    "id": "call_err_01",
                    "name": "get_employee",
                    "arguments": json.dumps({"employee_id": "999"}),
                }
            ],
            "tokens_used": 30,
        },
        {"content": "抱歉，未找到该员工的信息。", "tool_calls": [], "tokens_used": 50},
    ]
    error_result = json.dumps({"error": "员工 999 不存在"}, ensure_ascii=False)

    with (
        patch("core.agent.chat_stream", new=make_mock_stream(rounds)),
        patch("core.agent.execute_tool", new=AsyncMock(return_value=error_result)),
    ):
        from core.agent import run_agent

        chunks = []
        metadata = {}
        async for item in run_agent(conv_id, "员工999是谁？", "req_test_003"):
            if isinstance(item, dict):
                metadata = item
            else:
                chunks.append(item)

    final_text = "".join(chunks)
    assert len(final_text) > 0
    assert metadata.get("status") in ("ok", "rejected", None)


# ── 测试 4：真流式——文本必须分多帧下发，而不是一次整块 ──────

@pytest.mark.asyncio
async def test_agent_streams_in_multiple_frames():
    """Agent 应把 LLM 的文本增量分帧 yield，验证的是"真流式"。"""
    from db import repos

    conv_id = await repos.get_or_create_conversation("web", "test_user4", "sess_004")
    rounds = [{"content": "这是一段需要分帧返回的回答内容。", "tool_calls": [], "tokens_used": 12}]

    with patch("core.agent.chat_stream", new=make_mock_stream(rounds)):
        from core.agent import run_agent

        frames = []
        async for item in run_agent(conv_id, "测试流式", "req_test_004"):
            if not isinstance(item, dict):
                frames.append(item)

    assert len(frames) >= 2, f"期望多帧，实际 {len(frames)} 帧"
    assert "".join(frames) == "这是一段需要分帧返回的回答内容。"
