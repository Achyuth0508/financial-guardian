"""Test configuration.

Tests run against a REAL Postgres test database (financial_guardian_test),
because the behaviour under test (advisory locks, triggers, role grants)
only exists in Postgres. The app connects as the least-privilege role; the
owner engine is used only for setup and for simulating an attacker.
"""

import os

# Must run before importing anything from `app`, which reads settings at import.
os.environ["DATABASE_URL"] = os.environ["TEST_APP_DATABASE_URL"]
os.environ["MIGRATION_DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
# Tests must never call the real LLM or write into the demo storage volume.
os.environ["GEMINI_API_KEY"] = ""
os.environ["STORAGE_DIR"] = "/tmp/fg-test-storage"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402

from alembic import command  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models.auth import Role, User  # noqa: E402
from app.security.passwords import hash_password  # noqa: E402

TEST_PASSWORD = "test-password-123"


@pytest.fixture(scope="session")
def owner_engine():
    engine = create_engine(os.environ["TEST_DATABASE_URL"])
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    cfg.attributes["url"] = os.environ["TEST_DATABASE_URL"]
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_db(owner_engine):
    """Empty mutable tables before each test. Only the owner can do this, and
    only by explicitly disabling the append-only triggers."""
    from app.security.rate_limit import llm_requests, login_failures

    login_failures.reset()
    llm_requests.reset()
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER USER"))
        conn.execute(text(
            "TRUNCATE audit_events, jobs, agent_reviews, citation_checks, agent_steps, agent_runs, llm_calls, evidence_records, document_chunks, policy_documents, documents, users, escalations, reviewer_actions, risk_indicators, investigations, "
            "transaction_scores, model_runs, transactions, ingestion_batches, counterparties, customer_profiles, "
            "customers, compliance_rules RESTART IDENTITY CASCADE"
        ))
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER USER"))
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def make_user(db):
    def _make(role: str, email: str | None = None) -> User:
        role_obj = db.scalar(select(Role).where(Role.name == role))
        user = User(
            email=email or f"{role}@test.example",
            full_name=f"Test {role}",
            password_hash=hash_password(TEST_PASSWORD),
            role_id=role_obj.id,
        )
        db.add(user)
        db.commit()
        return user

    return _make


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def login(client):
    def _login(email: str) -> dict:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
        assert r.status_code == 200, r.text
        client.cookies.clear()  # tests use explicit Bearer headers
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login


@pytest.fixture(scope="session")
def _test_collections():
    """Create the `test_` collections once per session (index creation is slow)."""
    from app.rag.store import COLLECTIONS, ensure_collections, get_client
    from tests.fakes import HashEmbedder

    client = get_client()
    for c in COLLECTIONS:
        if client.collection_exists("test_" + c):
            client.delete_collection("test_" + c)
    ensure_collections(HashEmbedder.dimension, client, prefix="test_")
    return client


@pytest.fixture(autouse=True)
def rag_isolation(_test_collections):
    """Deterministic embeddings, emptied `test_` Qdrant collections, no LLM unless a test installs a fake."""
    from qdrant_client import models

    from app.llm.provider import set_llm
    from app.rag.embeddings import set_embedder
    from app.rag.store import COLLECTIONS, VectorStore, set_store
    from tests.fakes import HashEmbedder, HashSparse

    for c in COLLECTIONS:
        _test_collections.delete("test_" + c, points_selector=models.FilterSelector(filter=models.Filter()), wait=True)
    set_embedder(HashEmbedder(), HashSparse())
    set_store(VectorStore(prefix="test_"))
    set_llm(None)
    yield
    set_embedder(None)
    set_store(None)
    set_llm(None)
