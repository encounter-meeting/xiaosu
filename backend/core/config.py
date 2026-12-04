"""应用配置：从环境变量 / .env 读取，强类型校验。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局配置。启动时校验，缺失只报变量名不报值。"""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    llm_base_url: str = Field(default="", validation_alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", validation_alias="LLM_API_KEY")
    llm_model: str = Field(default="", validation_alias="LLM_MODEL")

    # Embedding
    embedding_base_url: str = Field(default="", validation_alias="EMBEDDING_BASE_URL")
    embedding_api_key: str = Field(default="", validation_alias="EMBEDDING_API_KEY")
    embedding_model: str = Field(default="qwen3.7-text-embedding", validation_alias="EMBEDDING_MODEL")
    # 向量维度必须与 embedding 模型一致；换模型时同步修改，否则 Chroma 维度冲突
    embedding_dimensions: int = Field(default=1024, validation_alias="EMBEDDING_DIMENSIONS")

    # RAG
    rag_reject_threshold: float = Field(default=0.45, validation_alias="RAG_REJECT_THRESHOLD")
    rag_top_k: int = Field(default=5, validation_alias="RAG_TOP_K")
    chunk_size: int = Field(default=500, validation_alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=80, validation_alias="CHUNK_OVERLAP")

    # 数据库
    database_path: str = Field(default="./data/xiaosu.db", validation_alias="DATABASE_PATH")

    # Chroma
    chroma_host: str = Field(default="localhost", validation_alias="CHROMA_HOST")
    chroma_port: int = Field(default=8001, validation_alias="CHROMA_PORT")

    # 日志
    log_dir: str = Field(default="./logs", validation_alias="LOG_DIR")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    # 应用
    app_host: str = Field(default="0.0.0.0", validation_alias="APP_HOST")
    app_port: int = Field(default=8000, validation_alias="APP_PORT")
    app_timezone: str = Field(default="Asia/Shanghai", validation_alias="APP_TIMEZONE")
    # 仓库根目录：Docker 内代码在 /app/core，向上三级会算成 /，必须显式指定
    project_root_env: str = Field(default="", validation_alias="PROJECT_ROOT")
    # 工具调用内部 Mock API 的地址：
    # 后端容器内可用 localhost；IM Worker 是独立容器，必须指向 compose 服务名 http://backend:8000
    internal_api_base_url: str = Field(default="", validation_alias="INTERNAL_API_BASE_URL")

    # 管理后台
    admin_password: str = Field(default="change-me", validation_alias="ADMIN_PASSWORD")

    # IM
    im_platform: str = Field(default="dingtalk", validation_alias="IM_PLATFORM")
    dingtalk_client_id: str = Field(default="", validation_alias="DINGTALK_CLIENT_ID")
    dingtalk_client_secret: str = Field(default="", validation_alias="DINGTALK_CLIENT_SECRET")

    # Agent
    max_tool_rounds: int = 4
    llm_timeout_seconds: float = 30.0
    session_history_turns: int = 10
    session_ttl_minutes: int = 30

    @property
    def project_root(self) -> Path:
        """仓库根目录：本地开发为 backend/ 的上级；Docker 内由 PROJECT_ROOT 显式指定。"""
        if self.project_root_env:
            return Path(self.project_root_env)
        return Path(__file__).resolve().parent.parent.parent

    @property
    def data_dir(self) -> Path:
        return self.project_root / "data"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def db_path(self) -> Path:
        p = Path(self.database_path)
        return p if p.is_absolute() else self.project_root / p

    @property
    def internal_api_base(self) -> str:
        """工具调用 Mock API 的基础地址（IM Worker 容器内需指向 backend 服务名）。"""
        return self.internal_api_base_url.rstrip("/") or f"http://localhost:{self.app_port}"

    def validate_required(self) -> list[str]:
        """返回缺失的必填变量名列表（只返回名字，不返回值）。"""
        required = [
            ("LLM_API_KEY", self.llm_api_key),
            ("LLM_MODEL", self.llm_model),
            ("EMBEDDING_API_KEY", self.embedding_api_key),
        ]
        return [name for name, val in required if not val]


@lru_cache
def get_settings() -> Settings:
    return Settings()
