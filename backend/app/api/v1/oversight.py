"""Escalations, reviewer activity, and pilot metrics computed from records."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.auth import User
from app.models.cases import CaseStatus, Escalation, Investigation, ReviewerAction
from app.models.monitoring import ModelRun, Transaction
from app.schemas.cases import ActionOut, EscalationOut
from app.security.deps import require_permission
from app.services.views import escalation_out

router = APIRouter(tags=["oversight"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_permission("cases:read"))]


@router.get("/escalations", response_model=list[EscalationOut])
def list_escalations(db: DB, user: Reader, status: Literal["open", "resolved", "all"] = "open") -> list[EscalationOut]:
    q = select(Escalation).order_by(Escalation.due_at)
    if status != "all":
        q = q.where(Escalation.status == status)
    escs = db.scalars(q).unique().all()
    if not user.has_permission("cases:read_all"):
        escs = [e for e in escs if e.investigation.assigned_to in (None, user.id)]
    return [escalation_out(e) for e in escs]


class _ActionFeed(ActionOut):
    case_ref: str


@router.get("/reviewer-actions", response_model=list[_ActionFeed])
def reviewer_actions(db: DB, _user: Annotated[User, Depends(require_permission("cases:read_all"))],
                     limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[_ActionFeed]:
    rows = db.execute(select(ReviewerAction, Investigation.case_ref)
                      .join(Investigation, Investigation.id == ReviewerAction.investigation_id)
                      .order_by(ReviewerAction.id.desc()).limit(limit)).all()
    return [_ActionFeed(**ActionOut.model_validate(a).model_dump(), case_ref=ref) for a, ref in rows]


@router.get("/metrics/pilot")
def pilot_metrics(db: DB, _user: Reader) -> dict:
    """Every number here is computed from database records at request time."""
    by_status = dict(db.execute(select(Investigation.status, func.count()).group_by(Investigation.status)).all())
    closed = db.execute(select(Investigation.outcome, func.count()).where(Investigation.status == CaseStatus.closed)
                        .group_by(Investigation.outcome)).all()
    reviewed = db.scalar(select(func.count(func.distinct(ReviewerAction.investigation_id)))) or 0
    escalated_ever = db.scalar(select(func.count(func.distinct(Escalation.investigation_id)))) or 0
    avg_hours = db.scalar(select(func.avg(func.extract("epoch", Investigation.closed_at - Investigation.created_at) / 3600))
                          .where(Investigation.closed_at.is_not(None)))
    decisions = dict(db.execute(select(ReviewerAction.action, func.count())
                                .where(ReviewerAction.action.in_(["approve", "request_information", "escalate", "resolve_escalation"]))
                                .group_by(ReviewerAction.action)).all())
    total_decisions = sum(decisions.values())
    model = db.scalar(select(ModelRun).where(ModelRun.is_active))
    model_eval = None
    if model:
        m = model.metrics["methods"]
        model_eval = {
            "version": model.version, "trained_at": model.trained_at.isoformat(), "mlflow_run_id": model.mlflow_run_id,
            "label_source": model.metrics.get("label_source"), "split": model.metrics.get("split"),
            "methods": {k: {x: m[k][x] for x in ("precision", "recall", "f1", "pr_auc", "confusion_matrix")} for k in m},
        }
    return {
        "data_notice": "Synthetic demo workspace. Case counts reflect seeded synthetic data and reviewer actions taken in this environment.",
        "cases_total": sum(by_status.values()),
        "cases_by_status": {s.value: by_status.get(s, 0) for s in CaseStatus},
        "cases_reviewed": reviewed,
        "cases_escalated": escalated_ever,
        "avg_review_duration_hours": round(float(avg_hours), 2) if avg_hours is not None else None,
        "closed_by_outcome": {o or "unknown": c for o, c in closed},
        "human_decisions": decisions,
        "human_approval_rate": round(decisions.get("approve", 0) / total_decisions, 3) if total_decisions else None,
        # Case-level false-positive rate would need confirmed outcomes per case; reviewers
        # record outcomes, not ground truth, so we don't compute it. Transaction-level
        # FP rates against synthetic labels are in model_evaluation.
        "false_positive_rate": None,
        "false_positive_rate_note": "Not computed for cases: no case-level ground truth exists. See model evaluation for transaction-level results on synthetic labels.",
        "transactions_total": db.scalar(select(func.count()).select_from(Transaction)),
        "model_evaluation": model_eval,
    }
