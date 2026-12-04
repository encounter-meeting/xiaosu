"""后台设置接口：切换模型（写数据库，覆盖 .env 中的 LLM_MODEL）。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from pydantic import BaseModel

from core.config import get_settings
from core.runtime import get_effective_llm_model, set_effective_llm_model

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ModelUpdate(BaseModel):
    model: str


@router.get("/model")
async def read_model():
    """当前生效的模型，以及 .env 里配置的默认模型。"""
    settings = get_settings()
    return {
        "model": await get_effective_llm_model(),
        "env_model": settings.llm_model,
    }


@router.put("/model")
async def update_model(payload: ModelUpdate):
    """切换模型：只影响后续请求，不需要重启服务。"""
    model = payload.model.strip()
    if not model or len(model) > 100:
        raise HTTPException(400, "模型名不能为空且不超过 100 个字符")
    await set_effective_llm_model(model)
    return {"model": model, "message": "已切换，后续请求使用新模型"}
