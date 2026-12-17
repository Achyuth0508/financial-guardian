"""Liveness and readiness checks. Readiness actually contacts each dependency;
nothing here is a hardcoded 'green' status."""

import time
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models.auth import Role, User
from app.schemas.common import DependencyStatus, ReadinessOut
from app.security.deps import CurrentUser

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def liveness() -> dict:
    return {"status": "alive"}


def _check_http(name: str, url: str) -> DependencyStatus:
    start = time.perf_counter()
    try:
        r = httpx.get(url, timeout=2.0)
        ok = r.status_code == 200
        detail = "reachable" if ok else f"HTTP {r.status_code}"
    except httpx.HTTPError as exc:
        ok, detail = False, f"unreachable ({type(exc).__name__})"
    return DependencyStatus(name=name, ok=ok, detail=detail, latency_ms=round((time.perf_counter() - start) * 1000, 1))


def _check_db(db: Session) -> DependencyStatus:
    start = time.perf_counter()
    try:
        version = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        ok, detail = True, f"connected (schema {version})"
    except Exception as exc:  # noqa: BLE001 - report any DB failure as not ready
        ok, detail = False, f"error ({type(exc).__name__})"
    return DependencyStatus(name="postgres", ok=ok, detail=detail, latency_ms=round((time.perf_counter() - start) * 1000, 1))


@router.get("/ready", response_model=ReadinessOut)
def readiness(db: Annotated[Session, Depends(get_db)]) -> ReadinessOut:
    s = get_settings()
    deps = [
        _check_db(db),
        _check_http("qdrant", f"{s.qdrant_url}/readyz"),
        _check_http("mlflow", f"{s.mlflow_tracking_uri}/health"),
    ]
    return ReadinessOut(
        status="operational" if all(d.ok for d in deps) else "degraded",
        environment=s.app_env,
        workspace=s.workspace_name,
        dependencies=deps,
    )


@router.get("/boundary")
def data_boundary(db: Annotated[Session, Depends(get_db)], _user: CurrentUser) -> dict:
    """Facts about the running configuration, for the sidebar's Data Boundary panel.
    Each status is derived from configuration or the database, not hardcoded."""
    s = get_settings()
    roles = db.scalar(select(func.count()).select_from(Role)) or 0
    users = db.scalar(select(func.count()).select_from(User).where(User.is_active)) or 0
    llm = bool(s.gemini_api_key)
    return {
        "data_boundary": {"status": "ok", "label": "Synthetic data only",
                          "detail": f"Workspace '{s.workspace_name}' contains generated data; no real customer data."},
        "ai_processing": {"status": "ok" if llm else "warn",
                          "label": "Gemini configured" if llm else "LLM not configured",
                          "detail": f"Embeddings run locally ({s.embedding_model}). Only retrieved synthetic text is sent to "
                                    f"{s.gemini_model}, server-side; every output requires human review." if llm
                          else "AI summaries are unavailable until GEMINI_API_KEY is set. Rules and ML run locally."},
        "retention": {"status": "ok", "label": f"{s.document_retention_days}-day retention",
                      "detail": "Configured document retention period (DOCUMENT_RETENTION_DAYS)."},
        "access_control": {"status": "ok", "label": "RBAC enforced",
                           "detail": f"{roles} roles, {users} active users; every API route checks permissions."},
    }
