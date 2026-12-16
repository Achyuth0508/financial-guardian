import threading

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.audit.verify import verify_chain
from app.audit.writer import GENESIS_HASH, append_event, canonical_json
from app.db import SessionLocal
from app.models.audit import AuditEvent


def _write(n: int, prefix: str = "test") -> None:
    with SessionLocal() as s:
        for i in range(n):
            append_event(s, event_type=f"{prefix}.event", entity_type="test", entity_id=i,
                         payload={"i": i, "nested": {"b": 2, "a": 1}, "amount": 1234.56})
        s.commit()


def _tamper(owner_engine, sql: str, **params) -> None:
    """Simulate an attacker with owner privileges who disables the trigger."""
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER USER"))
        conn.execute(text(sql), params)
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER USER"))


def test_empty_chain_verifies(db):
    r = verify_chain(db)
    assert r.ok and r.events_checked == 0 and r.head_hash == GENESIS_HASH


def test_chain_verifies_clean(db):
    _write(30)
    r = verify_chain(db, batch_size=7)  # small batch exercises pagination
    assert r.ok, r.reason
    assert r.events_checked == 30
    first = db.scalar(select(AuditEvent).order_by(AuditEvent.id).limit(1))
    assert first.prev_hash == GENESIS_HASH


def test_detects_payload_modification(db, owner_engine):
    _write(10)
    _tamper(owner_engine, "UPDATE audit_events SET payload = jsonb_set(payload, '{i}', '999') WHERE id = 5")
    r = verify_chain(db)
    assert not r.ok
    assert r.first_invalid_event_id == 5
    assert "modified" in r.reason
    assert r.events_checked == 4


def test_detects_modification_even_if_attacker_recomputes_that_hash(db, owner_engine):
    """Rewriting one event's hash breaks the next event's prev_hash link."""
    _write(10)
    _tamper(owner_engine, "UPDATE audit_events SET actor_id = 42, hash = repeat('a', 64) WHERE id = 5")
    r = verify_chain(db)
    assert not r.ok and r.first_invalid_event_id == 5


def test_detects_deleted_event(db, owner_engine):
    _write(10)
    _tamper(owner_engine, "DELETE FROM audit_events WHERE id = 6")
    r = verify_chain(db)
    assert not r.ok
    assert r.first_invalid_event_id == 7
    assert "deleted, inserted or reordered" in r.reason


def test_detects_reordered_events(db, owner_engine):
    _write(10)
    # Swap the contents of events 3 and 4 by moving ids.
    _tamper(owner_engine, "UPDATE audit_events SET id = -3 WHERE id = 3")
    _tamper(owner_engine, "UPDATE audit_events SET id = 3 WHERE id = 4")
    _tamper(owner_engine, "UPDATE audit_events SET id = 4 WHERE id = -3")
    r = verify_chain(db)
    assert not r.ok and r.first_invalid_event_id == 3


def test_database_rejects_a_forked_chain(db, owner_engine):
    """Two events claiming the same predecessor = a fork. UNIQUE(prev_hash)
    rejects it at the database level, independent of the advisory lock."""
    _write(5)
    prev = db.scalar(select(AuditEvent.hash).where(AuditEvent.id == 2))
    with pytest.raises(IntegrityError):
        _tamper(owner_engine, """
            INSERT INTO audit_events (id, ts, actor_id, event_type, entity_type, entity_id, payload, prev_hash, hash)
            VALUES (50, now(), 1, 'forged', 'test', 'x', '{}', :prev, repeat('f', 64))
        """, prev=prev)
    assert verify_chain(db).ok


def test_detects_inserted_event_with_fresh_prev_hash(db, owner_engine):
    _write(5)
    _tamper(owner_engine, "UPDATE audit_events SET id = id + 100 WHERE id > 2")
    _tamper(owner_engine, """
        INSERT INTO audit_events (id, ts, actor_id, event_type, entity_type, entity_id, payload, prev_hash, hash)
        VALUES (3, now(), 1, 'forged', 'test', 'x', '{}', repeat('b', 64), repeat('c', 64))
    """)
    r = verify_chain(db)
    assert not r.ok and r.first_invalid_event_id == 3


def test_app_role_cannot_update_or_delete(db):
    _write(3)
    for stmt in ("UPDATE audit_events SET actor_id = 1 WHERE id = 1",
                 "DELETE FROM audit_events WHERE id = 1",
                 "TRUNCATE audit_events"):
        with pytest.raises(DBAPIError, match="permission denied"):
            db.execute(text(stmt))
        db.rollback()


def test_trigger_blocks_owner_without_explicit_disable(owner_engine):
    _write(3)
    for stmt in ("UPDATE audit_events SET actor_id = 1 WHERE id = 1", "DELETE FROM audit_events WHERE id = 1"):
        with pytest.raises(DBAPIError, match="append-only"), owner_engine.begin() as conn:
            conn.execute(text(stmt))


def test_concurrent_writes_keep_a_single_linear_chain(db):
    threads, per_thread = 20, 25
    errors: list[BaseException] = []
    barrier = threading.Barrier(threads)

    def worker(t: int) -> None:
        try:
            barrier.wait()  # maximise contention
            for i in range(per_thread):
                with SessionLocal() as s:  # one transaction per event
                    append_event(s, event_type="concurrent", entity_type="test", entity_id=f"{t}-{i}")
                    s.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    pool = [threading.Thread(target=worker, args=(t,)) for t in range(threads)]
    for th in pool:
        th.start()
    for th in pool:
        th.join()

    assert not errors, errors
    total = threads * per_thread
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == total
    assert db.scalar(select(func.count(func.distinct(AuditEvent.prev_hash)))) == total
    r = verify_chain(db)
    assert r.ok, r.reason
    assert r.events_checked == total


def test_canonical_serialization_is_stable():
    a = canonical_json({"b": 1, "a": {"y": [1, 2], "x": "é"}, "f": 0.1})
    b = canonical_json({"f": 0.1, "a": {"x": "é", "y": [1, 2]}, "b": 1})
    assert a == b == '{"a":{"x":"é","y":[1,2]},"b":1,"f":0.1}'


def test_jsonb_roundtrip_does_not_change_hash(db):
    """JSONB reorders keys and normalises numbers; hashes must survive that."""
    with SessionLocal() as s:
        append_event(s, event_type="t", entity_type="t", entity_id=1,
                     payload={"z": 1, "a": [3, 2, 1], "amount": 10.50, "big": 12345678901234, "neg": -0.0001})
        s.commit()
    assert verify_chain(db).ok
