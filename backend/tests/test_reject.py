"""测试拒答机制（Mock 向量检索，不依赖真实 API）。"""

import json
import pytest
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_reject_when_similarity_below_threshold():
    """相似度低于阈值时，search_knowledge 工具返回"未找到"。"""
    # Mock 低相似度结果
    low_similarity_results = [
        {
            "chunk_id": "doc1_v1_0",
            "text": "这是一段无关内容",
            "filename": "员工手册.md",
            "locator": "第1段",
            "doc_id": "doc1",
            "similarity": 0.25,  # 低于默认阈值 0.45
        }
    ]

    with (
        patch("db.repos.list_documents", new=AsyncMock(return_value=[])),
        patch("core.knowledge.search", new=AsyncMock(return_value=low_similarity_results)),
    ):
        from core.tools import execute_tool

        result = await execute_tool(
            "search_knowledge",
            json.dumps({"query": "CEO的家庭住址是哪里"}),
        )
        data = json.loads(result)

    assert data["found"] is False
    assert "未找到" in data["message"] or "阈值" in data["message"]


@pytest.mark.asyncio
async def test_found_when_similarity_above_threshold():
    """相似度高于阈值时，返回检索结果。"""
    high_similarity_results = [
        {
            "chunk_id": "doc1_v1_0",
            "text": "员工入职满一年享有5天年假，满三年享有10天年假。",
            "filename": "员工手册.md",
            "locator": "年假制度 · 第1段",
            "doc_id": "doc1",
            "similarity": 0.82,  # 高于阈值
        }
    ]

    with (
        patch("db.repos.list_documents", new=AsyncMock(return_value=[])),
        patch("core.knowledge.search", new=AsyncMock(return_value=high_similarity_results)),
    ):
        from core.tools import execute_tool

        result = await execute_tool(
            "search_knowledge",
            json.dumps({"query": "年假多少天"}),
        )
        data = json.loads(result)

    assert data["found"] is True
    assert len(data["results"]) >= 1
    assert "员工手册.md" in data["results"][0]["source"]


@pytest.mark.asyncio
async def test_reject_on_empty_results():
    """知识库为空时返回"未找到"，不报错。"""
    with (
        patch("db.repos.list_documents", new=AsyncMock(return_value=[])),
        patch("core.knowledge.search", new=AsyncMock(return_value=[])),
    ):
        from core.tools import execute_tool

        result = await execute_tool(
            "search_knowledge",
            json.dumps({"query": "任意问题"}),
        )
        data = json.loads(result)

    assert data["found"] is False
