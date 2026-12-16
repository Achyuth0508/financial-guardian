"""Append-only, hash-chained audit writer.

Each event stores the hash of the previous event (prev_hash) and its own hash:

    hash = SHA-256( prev_hash + "\n" + canonical_json(event fields) )

Changing any stored field of any event changes its hash, which breaks the
link to the following event, so verify_chain() can locate the first altered
event.

Concurrency: two transactions appending at the same time could both read the
same "latest hash" and fork the chain. We prevent that by taking a Postgres
transaction-level advisory lock before reading the chain head. The lock is
released automatically when the caller's transaction commits or rolls back,
so the chain head read and the insert are serialized. The UNIQUE constraint
on prev_hash is a second, database-enforced guard against forks.
"""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.audit import AuditEvent

GENESIS_HASH = "0" * 64
# Arbitrary constant identifying the audit-chain advisory lock.
AUDIT_CHAIN_LOCK_KEY = 815_001


def canonical_json(value: Any) -> str:
    """Deterministic JSON: sorted keys, no whitespace, UTF-8 preserved."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _normalize_ts(ts: datetime) -> str:
    # Postgres returns timestamptz in the session time zone; always hash UTC.
    return ts.astimezone(UTC).isoformat(timespec="microseconds")


def compute_event_hash(
    *,
    prev_hash: str,
    ts: datetime,
    actor_id: int | None,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload: dict,
) -> str:
    body = canonical_json(
        {
            "ts": _normalize_ts(ts),
            "actor_id": actor_id,
            "event_type": event_type,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "payload": payload,
        }
    )
    return hashlib.sha256(f"{prev_hash}\n{body}".encode()).hexdigest()


def append_event(
    session: Session,
    *,
    event_type: str,
    entity_type: str,
    entity_id: str | int,
    actor_id: int | None = None,
    payload: dict | None = None,
) -> AuditEvent:
    """Append an event to the chain inside the caller's transaction.

    The caller must commit. Writing the audit event in the same transaction as
    the business change means both persist, or neither does.
    """
    # Round-trip the payload through canonical JSON so what we hash is exactly
    # what JSONB will give back (e.g. tuples become lists, datetimes strings).
    clean_payload = json.loads(canonical_json(payload or {}))

    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": AUDIT_CHAIN_LOCK_KEY})
    prev_hash = (
        session.execute(select(AuditEvent.hash).order_by(AuditEvent.id.desc()).limit(1)).scalar_one_or_none()
        or GENESIS_HASH
    )

    ts = datetime.now(UTC)
    event = AuditEvent(
        ts=ts,
        actor_id=actor_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id),
        payload=clean_payload,
        prev_hash=prev_hash,
        hash=compute_event_hash(
            prev_hash=prev_hash,
            ts=ts,
            actor_id=actor_id,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=str(entity_id),
            payload=clean_payload,
        ),
    )
    session.add(event)
    session.flush()
    return event
