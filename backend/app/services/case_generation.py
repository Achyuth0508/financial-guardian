"""Turn rule hits and anomaly flags into investigation cases.

Priority score (0–100) is a deterministic TRIAGE ORDERING, documented here so
reviewers can reproduce it:

    rule_part  = highest severity weight among rule hits (high 1.0, medium 0.6, low 0.3)
    ml_part    = highest score percentile among ML-flagged transactions (0–1)
    breadth    = 0.05 per additional distinct indicator type, capped at 0.20
    priority   = 100 * (0.50 * rule_part + 0.30 * ml_part + breadth)      # max exactly 100

It is not a probability of wrongdoing and must not be presented as one.
"""

from collections import defaultdict
from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.models.cases import CaseStatus, Investigation, RiskIndicator
from app.models.monitoring import ModelRun, Transaction, TransactionScore
from app.rules.definitions import SEVERITY_WEIGHT
from app.rules.engine import RuleHit, RuleSpec, evaluate_customer


def priority_score(rule_severities: list[str], ml_percentiles: list[float], n_types: int) -> float:
    rule_part = max((SEVERITY_WEIGHT[s] for s in rule_severities), default=0.0)
    ml_part = max(ml_percentiles, default=0.0)
    breadth = min(0.20, 0.05 * max(0, n_types - 1))
    # Weights sum to 1.0, so only a case that saturates every component reaches 100.
    return round(100 * (0.50 * rule_part + 0.30 * ml_part + breadth), 1)


def risk_category(priority: float) -> str:
    return "high" if priority >= 70 else "elevated" if priority >= 45 else "moderate"


def review_type(rule_ids: set[str]) -> str:
    if "WL-001" in rule_ids:
        return "Watchlist Review"
    if rule_ids == {"KYC-001"}:
        return "KYC Refresh"
    return "Transaction Monitoring"


def create_cases(session: Session, *, run: ModelRun, scores: pd.DataFrame, rule_hits: list[RuleHit],
                 missing_fields: dict[int, list[str]], rules: list[RuleSpec],
                 window_start: datetime, window_end: datetime) -> dict:
    # Skip indicators that were already raised by an earlier run (idempotent re-runs).
    seen = set(session.execute(select(RiskIndicator.transaction_id, RiskIndicator.rule_id, RiskIndicator.source)))
    open_case_customers = set(session.scalars(
        select(Investigation.customer_id).where(Investigation.status != CaseStatus.closed)))

    by_customer: dict[int, list[dict]] = defaultdict(list)
    for h in rule_hits:
        if (h.transaction_id, h.rule_id, "rule") not in seen:
            by_customer[h.customer_id].append({"source": "rule", "hit": h})

    flagged = scores[scores["is_anomaly"]]
    if not flagged.empty:
        rows = session.execute(
            select(Transaction.id, Transaction.customer_id, TransactionScore.explanation)
            .join(TransactionScore, TransactionScore.transaction_id == Transaction.id)
            .where(TransactionScore.model_run_id == run.id, Transaction.id.in_(flagged.index.tolist()))
        ).all()
        for tid, cid, expl in rows:
            if (tid, None, "ml") not in seen:
                by_customer[cid].append({"source": "ml", "tid": tid, "explanation": expl,
                                         "score": float(flagged.at[tid, "anomaly_score"]),
                                         "pct": float(flagged.at[tid, "score_percentile"])})

    # Customer-level KYC gaps raise a case on their own, too (once per customer).
    kyc_raised = set(session.scalars(select(RiskIndicator.customer_id).where(RiskIndicator.rule_id == "KYC-001")))
    for cid, fields in missing_fields.items():
        if fields and cid not in kyc_raised:
            for h in evaluate_customer(cid, fields, rules):
                by_customer[cid].append({"source": "rule", "hit": h})

    created, skipped = 0, 0
    for cid, items in by_customer.items():
        if not items:
            continue
        if cid in open_case_customers:
            skipped += 1
            continue
        rule_items = [i["hit"] for i in items if i["source"] == "rule"]
        ml_items = [i for i in items if i["source"] == "ml"]
        types = {h.rule_id for h in rule_items} | ({"ML"} if ml_items else set())
        prio = priority_score([h.severity for h in rule_items], [i["pct"] for i in ml_items], len(types))
        top = max(rule_items, key=lambda h: SEVERITY_WEIGHT[h.severity], default=None)
        title = top.detail if top else f"Statistical anomaly on {len(ml_items)} transaction(s)"

        inv = Investigation(case_ref="pending", customer_id=cid, review_type=review_type({h.rule_id for h in rule_items}),
                            title=title[:200], status=CaseStatus.new, priority_score=prio,
                            risk_category=risk_category(prio), detection_window_start=window_start,
                            detection_window_end=window_end)
        session.add(inv)
        session.flush()
        inv.case_ref = f"FG-{window_end:%Y}-{inv.id:05d}"

        for h in rule_items:
            session.add(RiskIndicator(investigation_id=inv.id, customer_id=cid, transaction_id=h.transaction_id,
                                      source="rule", rule_id=h.rule_id, severity=h.severity, title=h.title,
                                      detail=h.detail, evidence=h.evidence))
        for i in ml_items:
            top_feats = ", ".join(e["label"] for e in i["explanation"]) or "combination of features"
            session.add(RiskIndicator(
                investigation_id=inv.id, customer_id=cid, transaction_id=i["tid"], source="ml",
                model_run_id=run.id, severity="medium", title="Statistical anomaly (Isolation Forest)",
                detail=f"Anomaly score {i['score']:.3f}, rarer than {i['pct']:.1%} of training transactions. "
                       f"Most unusual: {top_feats}.",
                evidence={"anomaly_score": round(i["score"], 4), "score_percentile": round(i["pct"], 4),
                          "model_version": run.version, "explanation": i["explanation"]},
            ))
        append_event(session, event_type="investigation.created", entity_type="investigation", entity_id=inv.case_ref,
                     payload={"customer_id": cid, "priority_score": prio, "rule_hits": len(rule_items),
                              "ml_flags": len(ml_items), "source": "detection_run"})
        created += 1
    session.flush()
    return {"cases_created": created, "customers_skipped_open_case": skipped}
