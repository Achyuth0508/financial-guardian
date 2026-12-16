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
    document_retention_days: int = 365

    # Comma-separated list, e.g. "http://localhost:3000,http://127.0.0.1:3000"
    cors_origins: str = "http://localhost:3000"
    job_worker_threads: int = 2
    escalation_sla_hours: int = 48
    model_dir: str = "/data/storage/models"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
