from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from app.rules.definitions import DEFAULT_RULES
from app.rules.engine import RuleSpec, evaluate_customer, evaluate_transactions

RULES = [RuleSpec(r["id"], r["name"], r["severity"], r["scope"], r["config"]) for r in DEFAULT_RULES]
T0 = datetime(2026, 11, 1, 12, tzinfo=UTC)


def frame(**overrides) -> pd.DataFrame:
    """One unremarkable retail transaction; override columns to trigger rules."""
    row = {"id": 1, "customer_id": 10, "amount": 50.0, "ts": T0, "segment": "retail", "on_watchlist": False,
           "counterparty_name": "Cedar Foods Ltd", "log_amount_ratio": 0.0, "txn_count_24h": 1, "count_ratio_24h": 1.0,
           "log_velocity_ratio_24h": 0.5, "distinct_cp_7d": 2, "new_cp_7d": 0, "is_new_counterparty": 0,
           "hour_rarity": 0.1, "repeat_amount_7d": 0, "is_wire_or_cash": 0}
    row.update(overrides)
    return pd.DataFrame([row])


def ids(hits):
    return sorted(h.rule_id for h in hits)


def test_normal_transaction_triggers_nothing():
    assert evaluate_transactions(frame(), RULES) == []


def test_tm001_threshold_depends_on_segment():
    assert ids(evaluate_transactions(frame(amount=6000.0), RULES)) == ["TM-001"]
    assert evaluate_transactions(frame(amount=6000.0, segment="corporate"), RULES) == []


def test_tm002_baseline_deviation_requires_ratio_and_minimum_amount():
    assert "TM-002" in ids(evaluate_transactions(frame(amount=1500.0, log_amount_ratio=np.log(10)), RULES))
    assert "TM-002" not in ids(evaluate_transactions(frame(amount=500.0, log_amount_ratio=np.log(10)), RULES))
    assert "TM-002" not in ids(evaluate_transactions(frame(amount=1500.0, log_amount_ratio=np.log(7)), RULES))


def test_tm003_frequency_spike():
    assert ids(evaluate_transactions(frame(txn_count_24h=12, count_ratio_24h=6.0), RULES)) == ["TM-003"]
    assert evaluate_transactions(frame(txn_count_24h=12, count_ratio_24h=2.0), RULES) == []


def test_tm004_counts_near_threshold_transactions_in_trailing_7_days():
    rows = pd.concat([frame(id=i, amount=9500.0, ts=T0 + timedelta(days=2 * i)) for i in range(1, 5)], ignore_index=True)
    hits = [h for h in evaluate_transactions(rows, RULES) if h.rule_id == "TM-004"]
    # 3rd txn (day 6) has 3 in window [day 0..6]; 4th (day 8) has 3 in [day 1..8]; first two don't qualify.
    assert sorted(h.transaction_id for h in hits) == [3, 4]
    assert hits[0].evidence["occurrences_7d"] == 3


def test_tm004_ignores_other_customers_and_amounts_outside_band():
    rows = pd.concat([frame(id=1, amount=9500.0), frame(id=2, amount=9600.0, customer_id=11),
                      frame(id=3, amount=10_000.0), frame(id=4, amount=8000.0)], ignore_index=True)
    assert [h for h in evaluate_transactions(rows, RULES) if h.rule_id == "TM-004"] == []


def test_tm005_fanout_and_tm006_unusual_hour():
    assert ids(evaluate_transactions(frame(new_cp_7d=7, is_new_counterparty=1), RULES)) == ["TM-005"]
    assert ids(evaluate_transactions(frame(hour_rarity=0.99, log_amount_ratio=np.log(2)), RULES)) == ["TM-006"]


def test_watchlist_match_and_evidence_includes_config():
    hits = evaluate_transactions(frame(on_watchlist=True), RULES)
    assert ids(hits) == ["WL-001"]
    assert hits[0].severity == "high" and "rule_config" in hits[0].evidence


def test_disabled_rule_does_not_fire_and_config_changes_threshold():
    rules = [RuleSpec(r.id, r.name, r.severity, r.scope, r.config, enabled=r.id != "WL-001") for r in RULES]
    assert evaluate_transactions(frame(on_watchlist=True), rules) == []
    strict = [RuleSpec("TM-001", "x", "medium", "transaction",
                       {"thresholds_by_segment": {"retail": 40, "small_business": 1, "corporate": 1}})]
    assert ids(evaluate_transactions(frame(), strict)) == ["TM-001"]


def test_rules_are_deterministic():
    f = frame(amount=9500.0, on_watchlist=True, txn_count_24h=12, count_ratio_24h=6.0)
    assert evaluate_transactions(f, RULES) == evaluate_transactions(f, RULES)


def test_kyc_rule_reports_only_required_missing_fields():
    hits = evaluate_customer(10, ["occupation", "favourite_colour"], RULES)
    assert len(hits) == 1 and hits[0].evidence["missing_fields"] == ["occupation"]
    assert evaluate_customer(10, [], RULES) == []
