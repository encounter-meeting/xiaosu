"""运行时设置测试：数据库覆盖 .env 的模型选择。"""

import pytest


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")
    monkeypatch.setenv("DATABASE_PATH", db_file)
    from core.config import get_settings

    get_settings.cache_clear()


@pytest.fixture(autouse=True)
async def init_test_db(use_temp_db):
    from db.init import init_db

    await init_db()


@pytest.mark.asyncio
async def test_setting_roundtrip():
    from db import repos

    assert await repos.get_setting("llm_model") is None
    await repos.set_setting("llm_model", "deepseek-chat")
    assert await repos.get_setting("llm_model") == "deepseek-chat"
    await repos.set_setting("llm_model", "gpt-4o-mini")
    assert await repos.get_setting("llm_model") == "gpt-4o-mini"


@pytest.mark.asyncio
async def test_effective_model_falls_back_to_env(monkeypatch):
    from core import runtime
    from core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_model", "env-model")
    assert await runtime.get_effective_llm_model() == "env-model"

    await runtime.set_effective_llm_model("switched-model")
    assert await runtime.get_effective_llm_model() == "switched-model"


@pytest.mark.asyncio
async def test_last_im_event_is_recorded():
    from db import repos

    assert await repos.get_last_im_event_at() is None
    await repos.mark_event_processed("msg-1", "dingtalk")
    assert await repos.get_last_im_event_at() is not None
