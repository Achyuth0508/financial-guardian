from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.audit.verify import verify_chain
from app.models.audit import AuditEvent
from app.models.cases import CaseStatus, Escalation, Investigation, ReviewerAction
from app.models.monitoring import Customer, CustomerProfile, Transaction
from app.services.ingestion import IngestionError, ingest_transactions_csv
from app.services.workflow import WorkflowError, apply_action


@pytest.fixture
def customer(db):
    c = Customer(external_ref="CUST-00001", full_name="Test Person", segment="retail", country="GB",
                 risk_rating="low", onboarded_at=datetime(2024, 1, 1, tzinfo=UTC))
    c.profile = CustomerProfile(missing_fields=[])
    db.add(c)
    db.commit()
    return c


@pytest.fixture
def case(db, customer):
    counter = iter(range(1, 1000))

    def _make(risk="moderate", status=CaseStatus.new, assigned_to=None):
        inv = Investigation(case_ref=f"FG-T-{next(counter):04d}", customer_id=customer.id,
                            review_type="Transaction Monitoring", title="t", status=status, priority_score=50,
                            risk_category=risk, assigned_to=assigned_to)
        db.add(inv)
        db.commit()
        return inv
    return _make


# ------------------------------------------------------------- workflow ---

def test_full_happy_path_records_every_action_and_audit_event(db, case, make_user):
    analyst = make_user("analyst")
    inv = case()
    apply_action(db, inv, analyst, "start_investigation", "opening")
    apply_action(db, inv, analyst, "submit_for_review", "checks done")
    apply_action(db, inv, analyst, "approve", "explained", outcome="no_further_action")
    db.commit()
    assert inv.status == CaseStatus.closed and inv.outcome == "no_further_action" and inv.closed_at
    acts = db.scalars(select(ReviewerAction).order_by(ReviewerAction.id)).all()
    assert [(a.previous_status, a.new_status) for a in acts] == [
        ("new", "under_investigation"), ("under_investigation", "awaiting_human_review"),
        ("awaiting_human_review", "closed")]
    assert all(a.reviewer_id == analyst.id and a.reason for a in acts)
    events = db.scalars(select(AuditEvent.event_type).where(AuditEvent.event_type.like("review.%"))).all()
    assert events == ["review.start_investigation", "review.submit_for_review", "review.approve"]
    assert verify_chain(db).ok


@pytest.mark.parametrize("action,status", [
    ("approve", CaseStatus.new), ("approve", CaseStatus.under_investigation),
    ("submit_for_review", CaseStatus.closed), ("resolve_escalation", CaseStatus.awaiting_human_review),
])
def test_illegal_transitions_are_rejected(db, case, make_user, action, status):
    user = make_user("senior_reviewer")
    inv = case(status=status)
    with pytest.raises(WorkflowError) as e:
        apply_action(db, inv, user, action, "try", outcome="no_further_action")
    assert e.value.status_code == 409 and inv.status == status


def test_analyst_cannot_approve_high_risk_but_senior_can(db, case, make_user):
    analyst, senior = make_user("analyst"), make_user("senior_reviewer")
    inv = case(risk="high", status=CaseStatus.awaiting_human_review)
    with pytest.raises(WorkflowError) as e:
        apply_action(db, inv, analyst, "approve", "ok", outcome="no_further_action")
    assert e.value.status_code == 403
    apply_action(db, inv, senior, "approve", "ok", outcome="internal_referral")
    assert inv.status == CaseStatus.closed


def test_auditor_cannot_act_and_reason_and_outcome_are_required(db, case, make_user):
    inv = case(status=CaseStatus.awaiting_human_review)
    with pytest.raises(WorkflowError) as e:
        apply_action(db, inv, make_user("auditor"), "approve", "ok", outcome="no_further_action")
    assert e.value.status_code == 403
    analyst = make_user("analyst")
    with pytest.raises(WorkflowError, match="reason"):
        apply_action(db, inv, analyst, "escalate", "   ")
    with pytest.raises(WorkflowError, match="outcome"):
        apply_action(db, inv, analyst, "approve", "ok", outcome="declare_guilty")


def test_escalation_uses_configured_sla_and_resolution_closes_it(db, case, make_user):
    analyst, senior = make_user("analyst"), make_user("senior_reviewer")
    inv = case(status=CaseStatus.under_investigation)
    before = datetime.now(UTC)
    apply_action(db, inv, analyst, "escalate", "needs senior")
    db.commit()
    esc = db.scalar(select(Escalation))
    assert esc.status == "open"
    assert timedelta(hours=47.9) < esc.due_at - before < timedelta(hours=48.1)
    with pytest.raises(WorkflowError):
        apply_action(db, inv, analyst, "resolve_escalation", "x", outcome="no_further_action")
    apply_action(db, inv, senior, "resolve_escalation", "reviewed", outcome="enhanced_monitoring")
    db.commit()
    db.refresh(esc)
    assert esc.status == "resolved" and inv.status == CaseStatus.closed


# ------------------------------------------------------------ ingestion ---

HEADER = "external_id,customer_ref,counterparty_ref,counterparty_name,amount,currency,timestamp,direction,channel,category,synthetic_anomaly_pattern\n"


def test_ingestion_validates_rows_and_skips_duplicates(db, customer):
    csv = HEADER + "\n".join([
        "T1,CUST-00001,CP-1,Shop A,12.50,EUR,2026-11-01T10:00:00Z,debit,card,retail,",
        "T2,CUST-00001,CP-1,Shop A,-5,EUR,2026-11-01T10:00:00Z,debit,card,retail,",
        "T3,CUST-99999,CP-1,Shop A,5,EUR,2026-11-01T10:00:00Z,debit,card,retail,",
        "T4,CUST-00001,CP-2,Shop B,9500,EUR,not-a-date,debit,card,retail,",
        "T5,CUST-00001,CP-2,Shop B,9500,eur,2026-11-01T10:00:00Z,debit,teleport,retail,",
        "T6,CUST-00001,CP-2,Shop B,9500,EUR,2026-11-02T10:00:00Z,debit,cash,transfer,repeated_near_threshold",
        "T1,CUST-00001,CP-1,Shop A,12.50,EUR,2026-11-01T10:00:00Z,debit,card,retail,",
    ])
    batch = ingest_transactions_csv(db, csv.encode(), "t.csv", None)
    db.commit()
    assert (batch.accepted_count, batch.rejected_count) == (2, 5)
    errors = {e["external_id"]: e["error"] for e in batch.errors}
    assert "amount" in errors["T2"] and "unknown customer_ref" in errors["T3"]
    assert "timestamp" in errors["T4"] and "currency" in errors["T5"]
    labels = dict(db.execute(select(Transaction.external_id, Transaction.anomaly_pattern)).all())
    assert labels == {"T1": None, "T6": "repeated_near_threshold"}  # blank label stored as NULL, not "NaN"
    again = ingest_transactions_csv(db, csv.encode(), "t.csv", None)
    assert again.accepted_count == 0


def test_ingestion_rejects_malformed_files(db, customer):
    with pytest.raises(IngestionError, match="Missing required columns"):
        ingest_transactions_csv(db, b"a,b\n1,2\n", "x.csv", None)
    with pytest.raises(IngestionError):
        ingest_transactions_csv(db, b"\xff\xfe\x00garbage", "x.csv", None)
