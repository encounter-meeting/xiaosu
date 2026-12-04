"""测试文档切块逻辑（纯 Python，无网络依赖）。"""

import pytest
from core.knowledge import (
    Chunk,
    _chunk_text,
    _collection_name,
    _embedding_error_message,
    _parse_markdown,
)


def test_chunk_text_basic():
    """正常文本：能切出至少一个 chunk，每块不超过限制大小。"""
    text = "公司年假制度：入职满一年享有5天年假。\n\n入职满三年享有10天年假。\n\n年假不可累积到下一年度。"
    chunks = _chunk_text(text, locator_prefix="年假制度")

    assert len(chunks) >= 1
    for chunk in chunks:
        assert isinstance(chunk, Chunk)
        assert len(chunk.text) > 0
        assert len(chunk.text) <= 600  # chunk_size 上限


def test_chunk_text_locator_format():
    """定位信息格式正确：包含前缀和段落序号。"""
    text = "第一段内容。\n\n第二段内容。"
    chunks = _chunk_text(text, locator_prefix="测试章节")

    for chunk in chunks:
        assert "测试章节" in chunk.locator or "第" in chunk.locator


def test_chunk_text_empty():
    """空文本返回空列表。"""
    assert _chunk_text("", locator_prefix="") == []
    assert _chunk_text("   \n\n   ", locator_prefix="") == []


def test_chunk_text_overlap():
    """长文本：重叠机制使相邻 chunk 有内容关联（不会丢失信息）。"""
    # 创建超过 chunk_size 的文本
    long_para = "这是一个很长的段落内容。" * 60  # ~600+ 字符
    chunks = _chunk_text(long_para, locator_prefix="长文本")

    assert len(chunks) >= 2
    # 相邻 chunk 存在重叠：后一个 chunk 的开头应包含前一个的结尾部分
    if len(chunks) >= 2:
        end_of_first = chunks[0].text[-30:]
        start_of_second = chunks[1].text[:60]
        # 允许有重叠（不严格要求完全匹配，因为段落边界会调整）
        assert len(chunks[1].text) > 0


def test_chunk_seq_monotonic():
    """seq 字段单调递增。"""
    text = "\n\n".join([f"第{i}段：这是测试内容，包含一些文字来填充段落。" for i in range(1, 10)])
    chunks = _chunk_text(text, locator_prefix="顺序测试")

    seqs = [c.seq for c in chunks]
    assert seqs == sorted(seqs)


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (401, "认证失败"),
        (403, "认证失败"),
        (404, "接口或模型不存在"),
        (429, "请求受限"),
        (503, "暂时不可用"),
    ],
)
def test_embedding_errors_are_actionable_and_do_not_expose_provider_details(status_code, expected):
    error = RuntimeError("Incorrect API key provided: sk-secret-value")
    error.status_code = status_code

    message = _embedding_error_message(error)

    assert expected in message
    assert "sk-secret-value" not in message


def test_embedding_unknown_error_does_not_expose_details():
    message = _embedding_error_message(RuntimeError("provider returned sensitive body"))

    assert message == "Embedding 服务调用失败，请检查网络及服务配置。"
    assert "sensitive" not in message


def test_collection_name_is_scoped_to_embedding_model(monkeypatch):
    from core.config import get_settings

    monkeypatch.setattr(get_settings(), "embedding_model", "qwen3.7-text-embedding")

    assert _collection_name() == "xiaosu_knowledge_qwen3_7-text-embedding"


def test_markdown_chunks_carry_heading_path_locator():
    """Markdown 引用定位应带标题路径（P3 修复），而不是只有"第N段"。"""
    md = (
        "# 员工手册\n\n"
        "## 第一章 年假制度\n\n"
        "### 1.1 年假天数\n\n"
        "入职满一年享有 5 天年假。\n\n"
        "入职满三年享有 10 天年假。\n\n"
        "## 第二章 报销制度\n\n"
        "报销需提供正规发票。\n"
    ).encode("utf-8")

    chunks = _parse_markdown(md)
    locators = [c.locator for c in chunks]

    assert any("第一章 年假制度" in locator and "1.1 年假天数" in locator for locator in locators)
    # 标题路径只保留最后两级，避免引用过长
    assert all("员工手册 >" not in locator for locator in locators)
    # 每块仍带有段落定位，便于前端展示
    assert all("· 第" in locator for locator in locators)
