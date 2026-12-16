"""Shared read-model builders used by several routers."""

from collections import defaultdict

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.cases import Escalation, RiskIndicator
from app.models.monitoring import Customer, ModelRun, Transaction, TransactionScore
from app.schemas.cases import EscalationOut, TransactionOut, UserRef


def transactions_out(db: Session, query: Select) -> list[TransactionOut]:
    txns = db.scalars(query).unique().all()
    ids = [t.id for t in txns]
    if not ids:
        return []
    active = db.scalar(select(ModelRun.id).where(ModelRun.is_active))
    scores = {s.transaction_id: s for s in db.scalars(
        select(TransactionScore).where(TransactionScore.transaction_id.in_(ids), TransactionScore.model_run_id == active))}
    rules: dict[int, list[str]] = defaultdict(list)
    for tid, rid in db.execute(select(RiskIndicator.transaction_id, RiskIndicator.rule_id).where(
            RiskIndicator.transaction_id.in_(ids), RiskIndicator.rule_id.is_not(None))):
        if rid not in rules[tid]:
            rules[tid].append(rid)
    refs = dict(db.execute(select(Customer.id, Customer.external_ref).where(
        Customer.id.in_({t.customer_id for t in txns}))).all())
    out = []
    for t in txns:
        s = scores.get(t.id)
        out.append(TransactionOut(
            id=t.id, external_id=t.external_id, customer_ref=refs[t.customer_id],
            counterparty_name=t.counterparty.name, counterparty_on_watchlist=t.counterparty.on_synthetic_watchlist,
            amount=float(t.amount), currency=t.currency, ts=t.ts, direction=t.direction, channel=t.channel,
            category=t.category, anomaly_score=s.anomaly_score if s else None,
            score_percentile=s.score_percentile if s else None, is_anomaly=s.is_anomaly if s else None,
            rule_ids=sorted(rules.get(t.id, [])),
        ))
    return out


def escalation_out(e: Escalation) -> EscalationOut:
    inv = e.investigation
    return EscalationOut(
        id=e.id, case_ref=inv.case_ref, investigation_id=inv.id, customer_ref=inv.customer.external_ref,
        reason=e.reason, status=e.status, due_at=e.due_at, resolution=e.resolution, resolved_at=e.resolved_at,
        created_at=e.created_at, raised_by=UserRef.model_validate(e.raiser),
        assignee=UserRef.model_validate(e.assignee) if e.assignee else None,
        risk_category=inv.risk_category, priority_score=inv.priority_score,
    )
