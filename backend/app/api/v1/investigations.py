from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.jobs.deps import JobRunnerDep
from app.models.auth import User
from app.models.cases import CaseStatus, Escalation, Investigation, ReviewerAction, RiskIndicator
from app.models.monitoring import Customer, ModelRun, Transaction, TransactionScore
from app.schemas.cases import (
    ActionOut, ActionRequest, CaseDetail, CaseListItem, CustomerDetail, DailyActivity, IndicatorOut, Page,
)
from app.security.deps import require_permission
from app.services import workflow
from app.services.views import escalation_out, transactions_out

router = APIRouter(prefix="/investigations", tags=["investigations"])
Reader = Annotated[User, Depends(require_permission("cases:read"))]
DB = Annotated[Session, Depends(get_db)]

SORTS = {
    "priority_desc": Investigation.priority_score.desc(),
    "priority_asc": Investigation.priority_score.asc(),
    "created_desc": Investigation.created_at.desc(),
    "created_asc": Investigation.created_at.asc(),
    "updated_desc": Investigation.updated_at.desc(),
}


def visible_cases(user: User) -> Select:
    q = select(Investigation)
    if not user.has_permission("cases:read_all"):
        q = q.where(or_(Investigation.assigned_to.is_(None), Investigation.assigned_to == user.id))
    return q


def get_visible_case(db: Session, user: User, case_ref: str) -> Investigation:
    inv = db.scalar(select(Investigation).where(Investigation.case_ref == case_ref))
    if inv is None or not workflow.can_view(user, inv):
        raise HTTPException(404, "Investigation not found")
    return inv


def _list_items(db: Session, invs: list[Investigation]) -> list[CaseListItem]:
    ids = [i.id for i in invs]
    counts = dict(db.execute(select(RiskIndicator.investigation_id, func.count()).where(
        RiskIndicator.investigation_id.in_(ids)).group_by(RiskIndicator.investigation_id)).all())
    slas = dict(db.execute(select(Escalation.investigation_id, Escalation.due_at).where(
        Escalation.investigation_id.in_(ids), Escalation.status == "open")).all())
    out = []
    for inv in invs:
        item = CaseListItem.model_validate(inv)
        item.status = inv.status.value
        item.indicator_count = counts.get(inv.id, 0)
        item.sla_due_at = slas.get(inv.id)
        out.append(item)
    return out


@router.get("", response_model=Page[CaseListItem])
def list_cases(
    db: DB, user: Reader,
    status: Annotated[list[CaseStatus] | None, Query()] = None,
    risk_category: Annotated[list[str] | None, Query()] = None,
    review_type: str | None = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    assigned: Literal["me", "unassigned", "any"] = "any",
    open_only: bool = False,
    sort: Literal["priority_desc", "priority_asc", "created_desc", "created_asc", "updated_desc"] = "priority_desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[CaseListItem]:
    query = visible_cases(user).join(Customer, Customer.id == Investigation.customer_id)
    conds = []
    if status:
        conds.append(Investigation.status.in_(status))
    if open_only:
        conds.append(Investigation.status != CaseStatus.closed)
    if risk_category:
        conds.append(Investigation.risk_category.in_(risk_category))
    if review_type:
        conds.append(Investigation.review_type == review_type)
    if assigned == "me":
        conds.append(Investigation.assigned_to == user.id)
    elif assigned == "unassigned":
        conds.append(Investigation.assigned_to.is_(None))
    if q:
        like = f"%{q.strip()}%"
        conds.append(or_(Investigation.case_ref.ilike(like), Customer.external_ref.ilike(like),
                         Customer.full_name.ilike(like), Investigation.title.ilike(like)))
    if conds:
        query = query.where(and_(*conds))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    invs = db.scalars(query.order_by(SORTS[sort], Investigation.id).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=_list_items(db, list(invs)), total=total or 0, page=page, page_size=page_size)


@router.get("/{case_ref}", response_model=CaseDetail)
def get_case(case_ref: str, db: DB, user: Reader) -> CaseDetail:
    inv = get_visible_case(db, user, case_ref)
    cust = inv.customer
    p = cust.profile
    indicators = db.scalars(select(RiskIndicator).where(RiskIndicator.investigation_id == inv.id)
                            .order_by(RiskIndicator.severity, RiskIndicator.id)).all()
    txn_ids = sorted({i.transaction_id for i in indicators if i.transaction_id})
    flagged = transactions_out(db, select(Transaction).where(Transaction.id.in_(txn_ids)).order_by(Transaction.ts))

    # 90 days of daily activity ending at the detection window, for the timeline chart.
    end = inv.detection_window_end or db.scalar(select(func.max(Transaction.ts)))
    activity: list[DailyActivity] = []
    if end is not None:
        start = end - timedelta(days=90)
        active_model = select(ModelRun.id).where(ModelRun.is_active).scalar_subquery()
        day = func.date_trunc("day", Transaction.ts)
        rows = db.execute(
            select(day, func.count(), func.sum(Transaction.amount),
                   func.count(TransactionScore.transaction_id).filter(TransactionScore.is_anomaly))
            .outerjoin(TransactionScore, and_(TransactionScore.transaction_id == Transaction.id,
                                                  TransactionScore.model_run_id == active_model))
            .where(Transaction.customer_id == cust.id, Transaction.ts >= start, Transaction.ts <= end)
            .group_by(day).order_by(day)
        ).all()
        activity = [DailyActivity(day=d.date().isoformat(), count=c, total=float(s or 0), flagged=f) for d, c, s, f in rows]

    actions = db.scalars(select(ReviewerAction).where(ReviewerAction.investigation_id == inv.id)
                         .order_by(ReviewerAction.created_at)).all()
    esc = db.scalar(select(Escalation).where(Escalation.investigation_id == inv.id).order_by(Escalation.id.desc()))
    return CaseDetail(
        case=_list_items(db, [inv])[0],
        customer=CustomerDetail(
            **{k: getattr(cust, k) for k in ("id", "external_ref", "full_name", "segment", "country", "risk_rating", "onboarded_at")},
            occupation=p.occupation if p else None,
            expected_monthly_volume=p.expected_monthly_volume if p else None,
            expected_monthly_txn_count=p.expected_monthly_txn_count if p else None,
            missing_fields=p.missing_fields if p else [],
        ),
        indicators=[IndicatorOut.model_validate(i) for i in indicators],
        flagged_transactions=flagged,
        activity=activity,
        actions=[ActionOut.model_validate(a) for a in actions],
        escalation=escalation_out(esc) if esc else None,
        available_actions=workflow.available_actions(user, inv),
        outcomes=workflow.OUTCOMES,
        detection_window_start=inv.detection_window_start,
        detection_window_end=inv.detection_window_end,
    )


@router.post("/{case_ref}/actions", response_model=ActionOut)
def take_action(case_ref: str, body: ActionRequest, db: DB, runner: JobRunnerDep,
                user: Annotated[User, Depends(require_permission("cases:review"))]) -> ActionOut:
    inv = get_visible_case(db, user, case_ref)
    # Row lock: two reviewers acting at once can't both transition from the same status.
    # Locked with a plain SELECT because Postgres refuses FOR UPDATE on outer-joined
    # (eager-loaded) relations; then reload the status under the lock.
    db.execute(select(Investigation.id).where(Investigation.id == inv.id).with_for_update())
    db.refresh(inv)
    try:
        record = workflow.apply_action(db, inv, user, body.action, body.reason, body.notes, body.outcome)
    except workflow.WorkflowError as exc:
        db.rollback()
        raise HTTPException(exc.status_code, str(exc)) from None
    db.commit()
    if inv.status == CaseStatus.closed:
        # Index the closed case as historical context (best effort, off the request path).
        runner.submit("case_history.index", {"investigation_id": inv.id}, created_by=user.id)
    return ActionOut.model_validate(record)
