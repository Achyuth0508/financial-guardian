from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import GENESIS_HASH, compute_event_hash
from app.models.audit import AuditEvent


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    events_checked: int
    head_hash: str
    first_invalid_event_id: int | None = None
    reason: str | None = None


def verify_chain(session: Session, batch_size: int = 1000) -> VerificationResult:
    """Recompute every hash in id order and check each prev_hash link.

    Detects: modified fields, deleted events in the middle of the chain,
    inserted or reordered events.
    Does NOT detect: removal of the most recent events (tail truncation), or a
    full rewrite of the chain by someone with database owner access. Detecting
    those needs the head hash anchored outside the database (see SECURITY.md).
    """
    expected_prev = GENESIS_HASH
    checked = 0
    last_id = 0

    while True:
        rows = session.scalars(
            select(AuditEvent).where(AuditEvent.id > last_id).order_by(AuditEvent.id).limit(batch_size)
        ).all()
        if not rows:
            break
        for ev in rows:
            if ev.prev_hash != expected_prev:
                return VerificationResult(
                    False, checked, expected_prev, ev.id,
                    "prev_hash does not match the previous event's hash "
                    "(an event was deleted, inserted or reordered)",
                )
            recomputed = compute_event_hash(
                prev_hash=ev.prev_hash,
                ts=ev.ts,
                actor_id=ev.actor_id,
                event_type=ev.event_type,
                entity_type=ev.entity_type,
                entity_id=ev.entity_id,
                payload=ev.payload,
            )
            if recomputed != ev.hash:
                return VerificationResult(
                    False, checked, expected_prev, ev.id,
                    "stored hash does not match recomputed hash (event content was modified)",
                )
            expected_prev = ev.hash
            checked += 1
            last_id = ev.id

    return VerificationResult(True, checked, expected_prev)
