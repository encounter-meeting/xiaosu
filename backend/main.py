"""小苏 AI 助手 · FastAPI 后端入口。"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from core.config import get_settings
from core.logger import get_logger, setup_logging
from db.init import init_db
from db import repos

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动/关闭钩子。"""
    settings = get_settings()
    setup_logging(settings.log_dir, settings.log_level)

    # 目录准备
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.data_dir.mkdir(parents=True, exist_ok=True)

    # 启动配置校验：只报缺失变量名
    missing = settings.validate_required()
    if missing:
        log.warning("config.missing_vars", variables=missing)

    # 初始化数据库
    await init_db()
    log.info("app.started", model=settings.llm_model)
    yield
    log.info("app.stopped")


app = FastAPI(
    title="小苏 AI 助手",
    description="公司内部 AI 助手后端：知识库问答 + 工具调用 + IM 集成",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS：允许前端本地开发
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """健康检查。"""
    return {"status": "ok"}


@app.get("/api/status")
async def status():
    """系统状态：当前生效模型、IM 最近活动（不回显 Key）。"""
    from core.runtime import get_effective_llm_model

    settings = get_settings()
    return {
        "llm_model": (await get_effective_llm_model()) or None,
        "llm_model_env": settings.llm_model or None,
        "embedding_model": settings.embedding_model or None,
        "llm_configured": bool(settings.llm_api_key),
        "embedding_configured": bool(settings.embedding_api_key),
        "im_platform": settings.im_platform,
        "im_last_event_at": await repos.get_last_im_event_at(),
        "rag_threshold": settings.rag_reject_threshold,
    }


# ── 路由挂载（后续阶段逐步启用） ──
def _register_routes() -> None:
    from api import documents, chat, logs_api, mock_api, settings_api

    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(logs_api.router)
    app.include_router(mock_api.router)
    app.include_router(settings_api.router)


# 测试/开发模式下可单独 import main 不挂路由
try:
    _register_routes()
except ImportError as e:
    log.warning("routes.deferred", reason=str(e))


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
    )
