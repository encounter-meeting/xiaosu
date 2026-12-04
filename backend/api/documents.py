"""文档管理 API：上传、列表、删除（触发向量索引）。"""

from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile

from core.config import get_settings
from core.logger import get_logger
from db import repos

router = APIRouter(prefix="/api/documents", tags=["documents"])
log = get_logger(__name__)

ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf", ".docx"}
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB

# 浏览器上传 .md 时通常不带 MIME，按扩展名兜底，避免库里全是 application/octet-stream
MIME_BY_EXTENSION = {
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


@router.get("")
async def list_documents():
    """列出所有文档及索引状态。"""
    docs = await repos.list_documents()
    return {"documents": docs}


@router.get("/chunks/{chunk_id}")
async def get_chunk_detail(chunk_id: str):
    """按 chunk_id 取回引用原文（Web 端点击引用后高亮定位用）。"""
    from core.knowledge import get_chunk

    chunk = await get_chunk(chunk_id)
    if not chunk:
        raise HTTPException(404, "片段不存在或已随文档删除")
    doc = await repos.get_document_by_id(chunk["doc_id"])
    return {
        **chunk,
        "document_status": doc["status"] if doc else "deleted",
        "document_deleted": doc is None,
    }


@router.post("/upload")
async def upload_document(file: UploadFile, background_tasks: BackgroundTasks):
    """上传文档，触发后台异步索引。同名文件自动替换旧版本。"""
    settings = get_settings()
    ext = _ext(file.filename or "")
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"不支持的文件格式：{ext}，支持：{', '.join(ALLOWED_EXTENSIONS)}")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(400, f"文件过大（{len(content) // 1024} KB），上限 20 MB")
    if len(content) == 0:
        raise HTTPException(400, "文件为空")

    # SHA-256 去重检测
    sha256 = hashlib.sha256(content).hexdigest()

    # 存入上传目录（内部随机文件名，防路径遍历）
    internal_name = f"{uuid.uuid4().hex}{ext}"
    upload_path = settings.uploads_dir / internal_name
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    upload_path.write_bytes(content)

    detected = file.content_type or ""
    mime = detected if detected and detected != "application/octet-stream" else MIME_BY_EXTENSION.get(ext, detected or "application/octet-stream")
    doc = await repos.upsert_document(
        filename=file.filename,
        sha256=sha256,
        mime=mime,
        size=len(content),
    )
    doc_id = doc["id"]

    # 后台异步索引
    background_tasks.add_task(_index_document, doc_id, upload_path, file.filename)
    log.info("document.upload", doc_id=doc_id, filename=file.filename, size=len(content))

    return {
        "id": doc_id,
        "filename": file.filename,
        "status": "pending",
        "message": "文件已接收，正在索引...",
    }


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, background_tasks: BackgroundTasks):
    """删除文档：立即从检索屏蔽，后台清理向量。"""
    doc = await repos.get_document_by_id(doc_id)
    if not doc:
        raise HTTPException(404, f"文档 {doc_id} 不存在")

    # 立即标记 deleting，使检索跳过此文档
    await repos.set_document_status(doc_id, "deleting")
    # 索引失败的文档（chunk_count=0）跳过 Chroma 清理，直接删数据库记录
    skip_chroma = doc.get("chunk_count", 0) == 0
    background_tasks.add_task(_delete_document_vectors, doc_id, doc["filename"], skip_chroma)
    log.info("document.delete_started", doc_id=doc_id, filename=doc["filename"])

    return {"message": f"文档 {doc['filename']} 正在删除"}


async def _index_document(doc_id: str, file_path: Path, original_name: str) -> None:
    """后台任务：解析文档 → 切块 → 写入 Chroma（版本原子切换）。"""
    from core.knowledge import index_document_atomic

    try:
        chunk_count = await index_document_atomic(doc_id, file_path, original_name)
        await repos.set_document_status(doc_id, "indexed", chunk_count=chunk_count)
        log.info("document.indexed", doc_id=doc_id, chunks=chunk_count)
    except Exception as e:
        await repos.set_document_status(doc_id, "failed", error=str(e))
        log.error("document.index_failed", doc_id=doc_id, error=str(e))


async def _delete_document_vectors(doc_id: str, filename: str, skip_chroma: bool = False) -> None:
    """后台任务：清理向量库中该文档的所有 chunk。"""
    from core.knowledge import delete_document_vectors

    try:
        if not skip_chroma:
            await delete_document_vectors(doc_id)
        await repos.delete_document(doc_id)
        log.info("document.deleted", doc_id=doc_id, filename=filename)
    except Exception as e:
        await repos.set_document_status(doc_id, "failed", error=f"删除失败: {e}")
        log.error("document.delete_failed", doc_id=doc_id, error=str(e))
