"""运行时设置：数据库覆盖 .env（目前用于后台切换 LLM 模型）。"""

from __future__ import annotations

from core.config import get_settings
from db import repos

MODEL_KEY = "llm_model"


async def get_effective_llm_model() -> str:
    """优先用后台设置的模型，没有设置时回落到 .env。"""
    try:
        override = await repos.get_setting(MODEL_KEY)
    except Exception:
        override = None
    return override or get_settings().llm_model


async def set_effective_llm_model(model: str) -> None:
    await repos.set_setting(MODEL_KEY, model)
