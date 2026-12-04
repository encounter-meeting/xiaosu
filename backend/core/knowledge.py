"""知识库管线：文档解析 → 切块 → Embedding → Chroma。版本原子切换。"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import NamedTuple

import chromadb
from chromadb.config import Settings as ChromaSettings

from core.config import get_settings
from core.logger import get_logger

log = get_logger(__name__)


# ── Chroma 客户端（单例） ──────────────────────────────────

_chroma_client: chromadb.AsyncHttpClient | None = None


async def _get_chroma() -> chromadb.AsyncHttpClient:
    global _chroma_client
    if _chroma_client is None:
        s = get_settings()
        # Bypass Windows system proxies for local or Docker-network Chroma hosts.
        no_proxy_hosts = {
            part.strip()
            for value in (os.environ.get("NO_PROXY", ""), os.environ.get("no_proxy", ""))
            for part in value.split(",")
            if part.strip()
        }
        no_proxy_hosts.add(s.chroma_host)
        if s.chroma_host.lower() in {"localhost", "127.0.0.1"}:
            no_proxy_hosts.update({"localhost", "127.0.0.1"})
        no_proxy = ",".join(sorted(no_proxy_hosts))
        os.environ["NO_PROXY"] = no_proxy
        os.environ["no_proxy"] = no_proxy
        _chroma_client = await chromadb.AsyncHttpClient(
            host=s.chroma_host,
            port=s.chroma_port,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _chroma_client


def _collection_name() -> str:
    """Keep vectors from different embedding models in separate collections."""
    model = get_settings().embedding_model
    suffix = re.sub(r"[^a-zA-Z0-9_-]+", "_", model).strip("_-") or "default"
    return f"xiaosu_knowledge_{suffix}"[:63]


async def _get_collection():
    client = await _get_chroma()
    return await client.get_or_create_collection(
        name=_collection_name(),
        metadata={"hnsw:space": "cosine"},
    )


# ── Chunk 数据结构 ─────────────────────────────────────────

class Chunk(NamedTuple):
    text: str
    locator: str   # 人类可读定位，如 "第2页" / "年假制度 > 第3段"
    seq: int


# ── 文档解析 ──────────────────────────────────────────────

def _split_markdown_sections(text: str) -> list[tuple[str, str]]:
    """按 Markdown 标题切分，返回 [(标题路径, 正文)]。

    标题路径示例："第一章 年假制度 > 1.1 年假天数"，用于引用定位；
    没有标题的文档退化为单段（前缀为空）。
    """
    sections: list[tuple[str, list[str]]] = []
    stack: list[tuple[int, str]] = []
    body: list[str] = []

    def flush() -> None:
        # 一级标题通常是文档标题（与文件名重复），不放进引用；其余只保留最后两级
        titles = [title for level, title in stack if level >= 2]
        if not titles:
            titles = [title for _, title in stack]
        path = " > ".join(titles[-2:])
        sections.append((path, list(body)))
        body.clear()

    for line in text.splitlines():
        matched = re.match(r"^(#{1,4})\s+(.*)$", line)
        if matched:
            flush()
            level = len(matched.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, matched.group(2).strip()))
        else:
            body.append(line)
    flush()

    result: list[tuple[str, str]] = []
    for path, lines in sections:
        joined = "\n".join(lines).strip()
        if joined:
            result.append((path, joined))
    return result


def _parse_markdown(content: bytes) -> list[Chunk]:
    text = content.decode("utf-8", errors="replace")
    chunks: list[Chunk] = []
    for heading_path, body in _split_markdown_sections(text):
        for chunk in _chunk_text(body, locator_prefix=heading_path):
            chunks.append(Chunk(chunk.text, chunk.locator, len(chunks)))
    return chunks


def _parse_txt(content: bytes) -> list[Chunk]:
    text = content.decode("utf-8", errors="replace")
    return _chunk_text(text, locator_prefix="")


def _parse_pdf(file_path: Path) -> list[Chunk]:
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError("pdfplumber 未安装，无法解析 PDF")

    chunks = []
    with pdfplumber.open(str(file_path)) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text() or ""
            if not page_text.strip():
                continue
            page_chunks = _chunk_text(page_text, locator_prefix=f"第{page_no}页")
            # 更新 seq 偏移
            offset = len(chunks)
            chunks.extend([Chunk(c.text, c.locator, c.seq + offset) for c in page_chunks])
    return chunks


def _parse_docx(file_path: Path) -> list[Chunk]:
    try:
        from docx import Document
    except ImportError:
        raise RuntimeError("python-docx 未安装，无法解析 DOCX")

    doc = Document(str(file_path))
    segments = []
    current_heading = ""
    buffer = []

    for para in doc.paragraphs:
        if not para.text.strip():
            continue
        if para.style.name.startswith("Heading"):
            if buffer:
                segments.append((current_heading, " ".join(buffer)))
                buffer = []
            current_heading = para.text.strip()
        else:
            buffer.append(para.text.strip())

    if buffer:
        segments.append((current_heading, " ".join(buffer)))

    chunks = []
    for heading, body in segments:
        locator_prefix = heading if heading else "正文"
        for chunk in _chunk_text(body, locator_prefix=locator_prefix):
            chunks.append(Chunk(chunk.text, chunk.locator, len(chunks)))
    return chunks


def _chunk_text(text: str, locator_prefix: str) -> list[Chunk]:
    """将文本切块：优先按段落，超长则强制切分。带重叠。"""
    settings = get_settings()
    size = settings.chunk_size
    overlap = settings.chunk_overlap

    # 按段落分割（双换行）
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if not paragraphs:
        return []

    chunks = []
    buf = ""
    para_idx = 0

    for para in paragraphs:
        para_idx += 1
        if len(buf) + len(para) + 1 <= size:
            buf = (buf + "\n" + para).strip() if buf else para
        else:
            if buf:
                locator = f"{locator_prefix} · 第{len(chunks)+1}段" if locator_prefix else f"第{len(chunks)+1}段"
                chunks.append(Chunk(buf, locator, len(chunks)))
                # overlap：保留 buf 末尾若干字
                buf = buf[-overlap:] + "\n" + para if overlap else para
            else:
                # 单段超长，强制切
                while len(para) > size:
                    locator = f"{locator_prefix} · 第{len(chunks)+1}段" if locator_prefix else f"第{len(chunks)+1}段"
                    chunks.append(Chunk(para[:size], locator, len(chunks)))
                    para = para[size - overlap:]
                buf = para

    if buf.strip():
        locator = f"{locator_prefix} · 第{len(chunks)+1}段" if locator_prefix else f"第{len(chunks)+1}段"
        chunks.append(Chunk(buf.strip(), locator, len(chunks)))

    return chunks


def _parse(file_path: Path, original_name: str) -> list[Chunk]:
    ext = Path(original_name).suffix.lower()
    content = file_path.read_bytes()
    if ext in (".md", ".txt"):
        return _parse_markdown(content) if ext == ".md" else _parse_txt(content)
    elif ext == ".pdf":
        return _parse_pdf(file_path)
    elif ext == ".docx":
        return _parse_docx(file_path)
    raise ValueError(f"不支持的格式：{ext}")


# ── Embedding ─────────────────────────────────────────────

def _embedding_error_message(error: Exception) -> str:
    """Translate provider errors without exposing credentials or response bodies."""
    status_code = getattr(error, "status_code", None)
    if status_code in (401, 403):
        return "Embedding 认证失败，请检查 EMBEDDING_API_KEY 是否有效且有权限。"
    if status_code == 404:
        return "Embedding 接口或模型不存在，请检查 EMBEDDING_BASE_URL 和 EMBEDDING_MODEL。"
    if status_code == 429:
        return "Embedding 服务请求受限，请检查账户额度或稍后重试。"
    if isinstance(status_code, int) and status_code >= 500:
        return "Embedding 服务暂时不可用，请稍后重试。"
    if type(error).__name__ in ("APIConnectionError", "ConnectError", "ConnectTimeout"):
        return (
            "Embedding 服务连接失败（网络或代理问题）：请检查本机网络，"
            "若开着代理/加速器，把 EMBEDDING_BASE_URL 的域名加入直连规则后重试。"
        )
    return "Embedding 服务调用失败，请检查网络及服务配置。"


async def _embed(texts: list[str]) -> list[list[float]]:
    from openai import AsyncOpenAI

    s = get_settings()
    client = AsyncOpenAI(api_key=s.embedding_api_key, base_url=s.embedding_base_url)
    try:
        resp = await client.embeddings.create(
            input=texts,
            model=s.embedding_model,
            dimensions=s.embedding_dimensions,
            encoding_format="float",
        )
    except Exception as exc:
        log.error(
            "knowledge.embedding_failed",
            status_code=getattr(exc, "status_code", None),
            error_type=type(exc).__name__,
        )
        raise RuntimeError(_embedding_error_message(exc)) from None
    return [item.embedding for item in resp.data]


# ── 版本原子切换 ───────────────────────────────────────────

async def index_document_atomic(doc_id: str, file_path: Path, original_name: str) -> int:
    """解析 → 切块 → Embedding → 写 Chroma（新版本 staging），成功后删旧 chunk，失败保留旧版。"""
    chunks = _parse(file_path, original_name)
    if not chunks:
        raise ValueError("文档解析后无内容")

    version_prefix = f"v_{uuid.uuid4().hex[:8]}"
    texts = [c.text for c in chunks]

    # 分批 embed（防单次过多 token）
    batch_size = 20
    embeddings = []
    for i in range(0, len(texts), batch_size):
        batch_embeddings = await _embed(texts[i : i + batch_size])
        embeddings.extend(batch_embeddings)

    collection = await _get_collection()

    # 生成新版本的 chunk IDs
    new_ids = [f"{doc_id}_{version_prefix}_{c.seq}" for c in chunks]
    metadatas = [
        {
            "doc_id": doc_id,
            "filename": original_name,
            "locator": c.locator,
            "seq": c.seq,
            "version": version_prefix,
            "text_preview": c.text[:100],
        }
        for c in chunks
    ]

    # 写入（staging）
    await collection.add(
        ids=new_ids,
        embeddings=embeddings,
        documents=texts,
        metadatas=metadatas,
    )

    # 原子切换：删除旧版本（前缀匹配 doc_id，排除新版本）
    try:
        existing = await collection.get(where={"doc_id": {"$eq": doc_id}})
        old_ids = [
            eid for eid in existing["ids"]
            if not eid.startswith(f"{doc_id}_{version_prefix}")
        ]
        if old_ids:
            await collection.delete(ids=old_ids)
    except Exception as e:
        log.warning("knowledge.old_version_cleanup_failed", doc_id=doc_id, error=str(e))

    return len(chunks)


async def delete_document_vectors(doc_id: str) -> None:
    """从 Chroma 删除该文档的所有 chunk。"""
    collection = await _get_collection()
    existing = await collection.get(where={"doc_id": {"$eq": doc_id}})
    if existing["ids"]:
        await collection.delete(ids=existing["ids"])
        log.info("knowledge.vectors_deleted", doc_id=doc_id, count=len(existing["ids"]))


# ── 检索 ──────────────────────────────────────────────────

async def search(query: str, top_k: int | None = None) -> list[dict]:
    """向量检索，返回最相关的 chunk 列表（含相似度得分）。"""
    s = get_settings()
    k = top_k or s.rag_top_k

    query_emb = await _embed([query])
    collection = await _get_collection()

    # 只查状态不为 deleting 的文档（通过 doc_id 过滤由上层处理，这里返回全部让 RAG 层过滤）
    results = await collection.query(
        query_embeddings=query_emb,
        n_results=min(k, 10),
        include=["documents", "metadatas", "distances"],
    )

    if not results["ids"] or not results["ids"][0]:
        return []

    items = []
    for i, chunk_id in enumerate(results["ids"][0]):
        distance = results["distances"][0][i]
        # Chroma cosine distance → similarity: similarity = 1 - distance
        similarity = round(1 - distance, 4)
        meta = results["metadatas"][0][i]
        items.append({
            "chunk_id": chunk_id,
            "text": results["documents"][0][i],
            "filename": meta.get("filename", ""),
            "locator": meta.get("locator", ""),
            "seq": meta.get("seq"),
            "doc_id": meta.get("doc_id", ""),
            "similarity": similarity,
        })

    return sorted(items, key=lambda x: x["similarity"], reverse=True)


async def get_chunk(chunk_id: str) -> dict | None:
    """按 chunk_id 取回原文片段（引用点击后用）。"""
    collection = await _get_collection()
    result = await collection.get(ids=[chunk_id], include=["documents", "metadatas"])
    if not result["ids"]:
        return None
    meta = result["metadatas"][0] or {}
    return {
        "chunk_id": chunk_id,
        "text": result["documents"][0] or "",
        "filename": meta.get("filename", ""),
        "locator": meta.get("locator", ""),
        "doc_id": meta.get("doc_id", ""),
        "version": meta.get("version", ""),
    }
