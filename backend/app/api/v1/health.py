"""Liveness and readiness checks. Readiness actually contacts each dependency;
nothing here is a hardcoded 'green' status."""

import time
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas.common import DependencyStatus, ReadinessOut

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
