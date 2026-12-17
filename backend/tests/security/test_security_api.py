"""Security tests: authentication on every route, the role matrix, throttling and input limits."""

import pytest

from app.security.rate_limit import SlidingWindowLimiter, llm_requests
from tests.conftest import TEST_PASSWORD

# (method, path) for every sensitive route. All must reject anonymous callers.
PROTECTED = [
    ("GET", "/api/v1/investigations"), ("GET", "/api/v1/investigations/FG-X"),
    ("POST", "/api/v1/investigations/FG-X/actions"), ("GET", "/api/v1/investigations/FG-X/report"),
    ("POST", "/api/v1/investigations/FG-X/agent-runs"), ("GET", "/api/v1/agent/runs/1"),
    ("GET", "/api/v1/transactions"), ("POST", "/api/v1/transactions/upload"),
    ("GET", "/api/v1/documents"), ("POST", "/api/v1/documents"), ("POST", "/api/v1/documents/search"),
    ("POST", "/api/v1/policies/ask"), ("GET", "/api/v1/audit/events"), ("GET", "/api/v1/audit/verify"),
    ("GET", "/api/v1/reporting/tool-executions"), ("GET", "/api/v1/reporting/llm-calls"),
    ("POST", "/api/v1/admin/retention/purge"), ("POST", "/api/v1/monitoring/train"),
    ("GET", "/api/v1/escalations"), ("GET", "/api/v1/metrics/pilot"), ("GET", "/api/v1/models"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_every_sensitive_route_requires_authentication(client, method, path):
    r = client.request(method, path)
    assert r.status_code == 401, (method, path, r.status_code)


def test_forged_and_garbage_tokens_are_rejected(client):
    for token in ["garbage", "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0.", ""]:
        r = client.get("/api/v1/investigations", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401


@pytest.fixture
def roles(make_user, login):
    return {r: login(make_user(r, f"{r}@sec.example").email)
            for r in ("admin", "analyst", "senior_reviewer", "auditor")}


# Expected status per role; 404/409/422 mean "authorized, then rejected on content".
MATRIX = {
    ("GET", "/api/v1/audit/events"): {"admin": 200, "analyst": 403, "senior_reviewer": 200, "auditor": 200},
    ("GET", "/api/v1/reporting/agent-runs"): {"admin": 200, "analyst": 403, "senior_reviewer": 200, "auditor": 200},
    ("POST", "/api/v1/admin/retention/purge"): {"admin": 202, "analyst": 403, "senior_reviewer": 403, "auditor": 403},
    ("POST", "/api/v1/monitoring/train"): {"admin": None, "analyst": 403, "senior_reviewer": 403, "auditor": 403},
    ("POST", "/api/v1/investigations/FG-NONE/actions"): {"admin": None, "analyst": 404, "senior_reviewer": 404, "auditor": 403},
    ("POST", "/api/v1/investigations/FG-NONE/agent-runs"): {"admin": None, "analyst": 404, "senior_reviewer": 404, "auditor": 403},
    ("GET", "/api/v1/reviewer-actions"): {"admin": 200, "analyst": 403, "senior_reviewer": 200, "auditor": 200},
}


def test_role_permission_matrix(client, roles):
    body = {"action": "add_note", "reason": "security test"}
    for (method, path), expected in MATRIX.items():
        for role, status in expected.items():
            if status is None:  # not asserted (would start real work)
                continue
            r = client.request(method, path, headers=roles[role], json=body if method == "POST" else None)
            assert r.status_code == status, (method, path, role, r.status_code, r.text[:200])


def test_login_is_throttled_after_repeated_failures(client, make_user):
    make_user("analyst", "victim@sec.example")
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"email": "victim@sec.example", "password": "wrong"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "victim@sec.example", "password": TEST_PASSWORD})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0  # even the right password is refused while throttled
    # other accounts are unaffected
    make_user("auditor", "other@sec.example")
    assert client.post("/api/v1/auth/login", json={"email": "other@sec.example", "password": TEST_PASSWORD}).status_code == 200


def test_successful_login_clears_failure_count(client, make_user):
    make_user("analyst", "u@sec.example")
    for _ in range(4):
        client.post("/api/v1/auth/login", json={"email": "u@sec.example", "password": "wrong"})
    assert client.post("/api/v1/auth/login", json={"email": "u@sec.example", "password": TEST_PASSWORD}).status_code == 200
    for _ in range(4):
        assert client.post("/api/v1/auth/login", json={"email": "u@sec.example", "password": "wrong"}).status_code == 401


def test_llm_endpoints_are_rate_limited_per_user(client, roles):
    for _ in range(llm_requests.max_events):
        llm_requests.hit("user:" + str(client.get("/api/v1/auth/me", headers=roles["analyst"]).json()["id"]))
    r = client.post("/api/v1/policies/ask", headers=roles["analyst"], json={"question": "What is the escalation SLA?"})
    assert r.status_code == 429
    # a different user still has budget (request reaches validation/retrieval, not the limiter)
    assert client.post("/api/v1/policies/ask", headers=roles["auditor"], json={"question": "x"}).status_code != 429


def test_sliding_window_expires():
    lim = SlidingWindowLimiter(2, 0.2)
    lim.hit("k"); lim.hit("k")  # noqa: E702
    assert lim.retry_after("k") > 0
    import time
    time.sleep(0.25)
    assert lim.retry_after("k") == 0


def test_oversized_and_malformed_inputs_are_rejected(client, roles):
    h = roles["senior_reviewer"]
    assert client.post("/api/v1/policies/ask", headers=h, json={"question": "x" * 5000}).status_code == 422
    assert client.get("/api/v1/investigations?q=" + "a" * 200, headers=h).status_code == 422
    assert client.get("/api/v1/documents/not-a-uuid", headers=h).status_code in (404, 422)
    assert client.get("/api/v1/documents/../../etc/passwd", headers=h).status_code == 404
    r = client.post("/api/v1/investigations/FG-X/actions", headers=h, content=b"{not json", 
                    )
    assert r.status_code in (404, 422)
