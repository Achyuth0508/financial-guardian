import uuid

from sqlalchemy import select

from app.models.audit import AuditEvent
from app.models.jobs import Job


def test_liveness(client):
    assert client.get("/api/v1/health").json() == {"status": "alive"}


def test_readiness_contacts_real_dependencies(client):
    body = client.get("/api/v1/health/ready").json()
    names = {d["name"]: d for d in body["dependencies"]}
    assert set(names) == {"postgres", "qdrant", "mlflow"}
    assert names["postgres"]["ok"], names["postgres"]
    # Qdrant and MLflow run in compose; status reflects actual reachability.
    assert body["status"] == ("operational" if all(d["ok"] for d in names.values()) else "degraded")


def test_login_success_sets_httponly_cookie_and_audits(client, make_user, db):
    make_user("analyst")
    r = client.post("/api/v1/auth/login", json={"email": "analyst@test.example", "password": "test-password-123"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "analyst"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert db.scalar(select(AuditEvent).where(AuditEvent.event_type == "auth.login"))


def test_login_failure_is_generic_and_audited(client, make_user, db):
    make_user("analyst")
    wrong_pw = client.post("/api/v1/auth/login", json={"email": "analyst@test.example", "password": "nope"})
    no_user = client.post("/api/v1/auth/login", json={"email": "ghost@test.example", "password": "nope"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()
    assert len(db.scalars(select(AuditEvent).where(AuditEvent.event_type == "auth.login_failed")).all()) == 2


def test_me_requires_authentication(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_me_returns_current_user(client, make_user, login):
    make_user("auditor")
    r = client.get("/api/v1/auth/me", headers=login("auditor@test.example"))
    assert r.status_code == 200 and r.json()["role"] == "auditor"


def test_rbac_analyst_cannot_read_audit_log(client, make_user, login):
    make_user("analyst")
    h = login("analyst@test.example")
    assert client.get("/api/v1/audit/events", headers=h).status_code == 403
    assert client.get("/api/v1/audit/verify", headers=h).status_code == 403


def test_auditor_can_verify_audit_chain(client, make_user, login):
    make_user("auditor")
    h = login("auditor@test.example")
    body = client.get("/api/v1/audit/verify", headers=h).json()
    assert body["ok"] is True
    assert body["events_checked"] >= 1  # the login itself was audited
    assert "head hash" in body["limitations"]
    page = client.get("/api/v1/audit/events?limit=10", headers=h).json()
    assert page["items"][0]["event_type"] == "auth.login"


def test_job_of_another_user_is_not_visible(client, make_user, login, db):
    owner = make_user("analyst", "owner@test.example")
    make_user("analyst", "other@test.example")
    job = Job(id=uuid.uuid4(), job_type="test.add", payload={}, created_by=owner.id)
    db.add(job)
    db.commit()
    assert client.get(f"/api/v1/jobs/{job.id}", headers=login("other@test.example")).status_code == 404
    assert client.get(f"/api/v1/jobs/{job.id}", headers=login("owner@test.example")).status_code == 200
