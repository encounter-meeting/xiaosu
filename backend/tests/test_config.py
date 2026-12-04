"""配置测试：内部 API 地址解析（IM Worker 容器内必须指向 backend 服务名）。"""

from core.config import Settings


def test_internal_api_base_defaults_to_localhost(monkeypatch):
    monkeypatch.delenv("INTERNAL_API_BASE_URL", raising=False)
    monkeypatch.setenv("APP_PORT", "8000")

    settings = Settings()

    assert settings.internal_api_base == "http://localhost:8000"


def test_internal_api_base_can_be_overridden_for_im_worker(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_BASE_URL", "http://backend:8000/")

    settings = Settings()

    # 末尾斜杠不能导致 //api/internal
    assert settings.internal_api_base == "http://backend:8000"
