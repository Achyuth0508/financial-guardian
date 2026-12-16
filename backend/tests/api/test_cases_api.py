from datetime import UTC, datetime

import pytest

from app.models.cases import CaseStatus, Investigation
from app.models.monitoring import Customer


@pytest.fixture
def cases(db, make_user):
    analyst = make_user("analyst", "a1@test.example")
    other = make_user("analyst", "a2@test.example")
    c = Customer(external_ref="CUST-00001", full_name="P", segment="retail", country="GB", risk_rating="low",
                 onboarded_at=datetime(2024, 1, 1, tzinfo=UTC))
    db.add(c)
    db.flush()
    rows = [("FG-1", None, 90, "high"), ("FG-2", analyst.id, 50, "elevated"), ("FG-3", other.id, 30, "moderate")]
    for ref, who, prio, risk in rows:
        db.add(Investigation(case_ref=ref, customer_id=c.id, review_type="Transaction Monitoring", title=ref,
                             status=CaseStatus.new, priority_score=prio, risk_category=risk, assigned_to=who))
    db.commit()
    return analyst


def refs(resp):
    return [i["case_ref"] for i in resp.json()["items"]]


def test_analyst_sees_unassigned_and_own_cases_only(client, login, cases):
    h = login("a1@test.example")
    assert refs(client.get("/api/v1/investigations", headers=h)) == ["FG-1", "FG-2"]
    assert client.get("/api/v1/investigations/FG-3", headers=h).status_code == 404


def test_auditor_sees_all_sorted_and_filtered(client, login, make_user, cases):
    make_user("auditor")
    h = login("auditor@test.example")
    assert refs(client.get("/api/v1/investigations?sort=priority_asc", headers=h)) == ["FG-3", "FG-2", "FG-1"]
    assert refs(client.get("/api/v1/investigations?risk_category=high", headers=h)) == ["FG-1"]
    assert refs(client.get("/api/v1/investigations?q=FG-2", headers=h)) == ["FG-2"]


def test_action_endpoint_enforces_state_machine_and_permissions(client, login, make_user, cases):
    h = login("a1@test.example")
    bad = client.post("/api/v1/investigations/FG-1/actions", headers=h,
                      json={"action": "approve", "reason": "skip ahead", "outcome": "no_further_action"})
    assert bad.status_code == 409
    ok = client.post("/api/v1/investigations/FG-1/actions", headers=h,
                     json={"action": "start_investigation", "reason": "looking into it"})
    assert ok.status_code == 200 and ok.json()["new_status"] == "under_investigation"
    detail = client.get("/api/v1/investigations/FG-1", headers=h).json()
    assert detail["case"]["assignee"]["full_name"] == "Test analyst"
    assert "submit_for_review" in detail["available_actions"]

    make_user("auditor")
    ha = login("auditor@test.example")
    assert client.post("/api/v1/investigations/FG-1/actions", headers=ha,
                       json={"action": "add_note", "reason": "note"}).status_code == 403


def test_pilot_metrics_are_computed_not_hardcoded(client, login, cases):
    body = client.get("/api/v1/metrics/pilot", headers=login("a1@test.example")).json()
    assert body["cases_total"] == 3 and body["cases_by_status"]["new"] == 3
    assert body["human_approval_rate"] is None and body["model_evaluation"] is None
    assert body["false_positive_rate"] is None


def test_rule_config_update_is_validated_and_audited(client, login, make_user, db):
    from app.services.monitoring import ensure_default_rules
    ensure_default_rules(db)
    db.commit()
    make_user("admin")
    h = login("admin@test.example")
    bad = client.patch("/api/v1/rules/TM-002", headers=h, json={"config": {"min_ratio": -1, "min_amount": 1000}, "reason": "x y"})
    assert bad.status_code == 422
    ok = client.patch("/api/v1/rules/TM-002", headers=h, json={"config": {"min_ratio": 6, "min_amount": 500}, "reason": "tuning"})
    assert ok.status_code == 200 and ok.json()["version"] == 2
    events = client.get("/api/v1/audit/events", headers=h).json()["items"]
    assert events[0]["event_type"] == "rule.updated" and events[0]["payload"]["before"]["config"]["min_ratio"] == 8.0
    make_user("analyst")
    assert client.patch("/api/v1/rules/TM-002", headers=login("analyst@test.example"),
                        json={"enabled": False, "reason": "nope"}).status_code == 403
