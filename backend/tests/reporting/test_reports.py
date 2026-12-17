"""Report export, execution-history endpoints and the retention trigger."""

from sqlalchemy import select

from app.models.audit import AuditEvent
from tests.agent.test_agent import case, good_report, run_agent, scripted  # noqa: F401  (fixture reuse)
from app.llm.base import AgentTurn


def test_json_report_contains_ai_run_checks_and_is_audited(db, case, client, login):  # noqa: F811
    run = run_agent(db, case, scripted([AgentTurn(text="done")], good_report()))
    assert run.status == "awaiting_review"
    h = login("senior@test.example")
    r = client.get("/api/v1/investigations/FG-T1/report", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rep = r.json()
    assert rep["case"]["case_ref"] == "FG-T1"
    assert rep["ai_investigation"]["run_id"] == run.id
    assert rep["ai_investigation"]["citation_checks"]
    assert "_validation" not in rep["ai_investigation"]["report"]  # internal fields stripped
    assert len(rep["export"]["content_sha256"]) == 64
    # content hash is stable across exports (only the export block changes)
    again = client.get("/api/v1/investigations/FG-T1/report", headers=h).json()
    assert again["export"]["content_sha256"] == rep["export"]["content_sha256"]
    db.expire_all()
    assert db.scalar(select(AuditEvent).where(AuditEvent.event_type == "report.exported")) is not None


def test_pdf_report_renders(db, case, client, login):  # noqa: F811
    h = login("senior@test.example")
    r = client.get("/api/v1/investigations/FG-T1/report?format=pdf", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_report_respects_case_visibility(db, case, client, login):  # noqa: F811
    inv = case["inv"]
    inv.assigned_to = case["senior"].id
    db.commit()
    h = login("a1@test.example")  # analyst, case assigned to someone else
    assert client.get("/api/v1/investigations/FG-T1/report", headers=h).status_code == 404


def test_execution_histories_are_auditor_only(db, case, client, login):  # noqa: F811
    run_agent(db, case, scripted([AgentTurn(text="done")], good_report()))
    aud = login("aud@test.example")
    tools = client.get("/api/v1/reporting/tool-executions", headers=aud).json()
    assert tools and all(t["case_ref"] == "FG-T1" for t in tools)
    runs = client.get("/api/v1/reporting/agent-runs", headers=aud).json()
    assert runs[0]["case_ref"] == "FG-T1"
    assert client.get("/api/v1/reporting/llm-calls", headers=aud).status_code == 200
    assert client.get("/api/v1/reporting/tool-executions", headers=login("a1@test.example")).status_code == 403


def test_retention_purge_requires_admin(db, case, client, login, make_user):  # noqa: F811
    make_user("admin", "adm@test.example")
    assert client.post("/api/v1/admin/retention/purge", headers=login("senior@test.example")).status_code == 403
    r = client.post("/api/v1/admin/retention/purge", headers=login("adm@test.example"))
    assert r.status_code == 202 and r.json()["job_id"]
