"""Application configuration, loaded from environment variables.

All secrets are read server-side only; nothing here is ever sent to the browser.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    workspace_name: str = "Synthetic Demo Workspace"

    # Least-privilege role used by the running application.
    database_url: str
    # Owner role, used only by Alembic.
    migration_database_url: str | None = None
    app_db_user: str = "fg_app"

    qdrant_url: str = "http://qdrant:6333"
    mlflow_tracking_uri: str = "http://mlflow:5000"
    storage_dir: str = "/data/storage"

    jwt_secret: str = Field(min_length=32)
    jwt_expires_minutes: int = 60
    jwt_algorithm: str = "HS256"

    gemini_api_key: str | None = None
    # Verified available on 2026-12-17; older 2.x names are retired for new keys.
    gemini_model: str = "gemini-3.5-flash"
    # Used when the primary model times out or is overloaded (observed on
    # 2026-12-17: flash models returning 504 while flash-lite answered in ~2 s).
    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"
    llm_timeout_seconds: int = 60

    # Local embedding model (FastEmbed / ONNX). The vector size is read from
    # the model at startup, never hardcoded.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # Cosine similarity below this is treated as "not relevant". Calibrated
    # against the seeded policy set; see docs/QDRANT_GUIDE.md.
    retrieval_min_score: float = 0.66
    max_upload_mb: int = 10
    document_retention_days: int = 365

    # Comma-separated list, e.g. "http://localhost:3000,http://127.0.0.1:3000"
    cors_origins: str = "http://localhost:3000"
    job_worker_threads: int = 2
    escalation_sla_hours: int = 48
    model_dir: str = "/data/storage/models"
    agent_max_tool_calls: int = 14

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
