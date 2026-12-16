"""Rules configuration, model runs, and triggering training/detection jobs."""

import copy
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.db import get_db
from app.jobs.deps import JobRunnerDep
from app.models.auth import User
from app.models.cases import ComplianceRule
from app.models.monitoring import ModelRun
from app.rules.definitions import DEFAULT_RULES
from app.schemas.cases import ModelRunOut, RuleOut, RuleUpdate
from app.security.deps import require_permission

router = APIRouter(tags=["monitoring"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_permission("cases:read"))]
Admin = Annotated[User, Depends(require_permission("admin:manage"))]

_DEFAULT_CONFIG = {r["id"]: r["config"] for r in DEFAULT_RULES}


def _validate_config(rule_id: str, new: dict) -> None:
    """A config edit must keep the default's keys and value types, and numbers must be positive."""
    default = _DEFAULT_CONFIG.get(rule_id, {})
    if set(new) != set(default):
        raise HTTPException(422, f"config keys must be exactly {sorted(default)}")
    for k, v in new.items():
        d = default[k]
        if isinstance(d, dict):
            if not isinstance(v, dict) or set(v) != set(d) or not all(isinstance(x, (int, float)) and x > 0 for x in v.values()):
                raise HTTPException(422, f"{k} must map {sorted(d)} to positive numbers")
        elif isinstance(d, list):
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise HTTPException(422, f"{k} must be a list of strings")
        elif isinstance(d, (int, float)) and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
            raise HTTPException(422, f"{k} must be a positive number")


@router.get("/rules", response_model=list[RuleOut])
def list_rules(db: DB, _u: Reader) -> list[ComplianceRule]:
    return list(db.scalars(select(ComplianceRule).order_by(ComplianceRule.id)))


@router.patch("/rules/{rule_id}", response_model=RuleOut)
def update_rule(rule_id: str, body: RuleUpdate, db: DB, user: Admin) -> ComplianceRule:
    rule = db.get(ComplianceRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Rule not found")
    before = {"enabled": rule.enabled, "config": copy.deepcopy(rule.config), "version": rule.version}
    if body.config is not None:
        _validate_config(rule_id, body.config)
        rule.config = body.config
    if body.enabled is not None:
        rule.enabled = body.enabled
    rule.version += 1
    append_event(db, event_type="rule.updated", entity_type="compliance_rule", entity_id=rule_id, actor_id=user.id,
                 payload={"before": before, "after": {"enabled": rule.enabled, "config": rule.config,
                                                      "version": rule.version}, "reason": body.reason})
    db.commit()
    return rule


@router.get("/models", response_model=list[ModelRunOut])
def list_models(db: DB, _u: Reader) -> list[ModelRun]:
    return list(db.scalars(select(ModelRun).order_by(ModelRun.id.desc()).limit(20)))


@router.post("/monitoring/train", status_code=202)
def train(runner: JobRunnerDep, user: Admin) -> dict:
    return {"job_id": str(runner.submit("ml.train_model", {"user_id": user.id}, created_by=user.id))}


@router.post("/monitoring/detect", status_code=202)
def detect(runner: JobRunnerDep, user: Admin, window_days: int = 30) -> dict:
    if not 1 <= window_days <= 180:
        raise HTTPException(422, "window_days must be between 1 and 180")
    return {"job_id": str(runner.submit("monitoring.run_detection", {"user_id": user.id, "window_days": window_days},
                                        created_by=user.id))}
