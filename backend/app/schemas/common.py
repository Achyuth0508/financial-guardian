import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth ----
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: str
    permissions: list[str]


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


# ---- health ----
class DependencyStatus(BaseModel):
    name: str
    ok: bool
    detail: str
    latency_ms: float | None = None


class ReadinessOut(BaseModel):
    status: Literal["operational", "degraded"]
    environment: str
    workspace: str
    dependencies: list[DependencyStatus]


# ---- jobs ----
class JobOut(ORMModel):
    id: uuid.UUID
    job_type: str
    status: str
    attempts: int
    result: dict | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


# ---- audit ----
class AuditEventOut(ORMModel):
    id: int
    ts: datetime
    actor_id: int | None
    event_type: str
    entity_type: str
    entity_id: str
    payload: dict
    prev_hash: str
    hash: str


class AuditPage(BaseModel):
    items: list[AuditEventOut]
    next_before_id: int | None


class AuditVerificationOut(BaseModel):
    ok: bool
    events_checked: int
    head_hash: str
    first_invalid_event_id: int | None
    reason: str | None
    limitations: str
