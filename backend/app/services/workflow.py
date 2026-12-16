"""Case review state machine.

Every status change goes through apply_action(), which:
  1. checks the action is allowed from the current status,
  2. checks the reviewer has the permission the action needs,
  3. records a ReviewerAction (who, what, why, from -> to),
  4. writes an audit event in the same transaction.
There is no other code path that changes Investigation.status, so no
automated component (rules, ML, or the AI agent) can close or escalate a case.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.writer import append_event
from app.config import get_settings
from app.models.auth import User
from app.models.cases import CaseStatus as S
from app.models.cases import Escalation, Investigation, ReviewerAction

# Outcomes a reviewer may approve. None of them is a determination of guilt.
OUTCOMES = {
    "no_further_action": "Activity explained; no further action",
    "enhanced_monitoring": "Close with enhanced monitoring of the customer",
    "internal_referral": "Refer to the internal financial-crime team for further assessment",
}


@dataclass(frozen=True)
class Transition:
    allowed_from: frozenset[S]
    to: S | None              # None = no status change (notes, assignment)
    permission: str
    needs_outcome: bool = False


TRANSITIONS: dict[str, Transition] = {
    "start_investigation": Transition(frozenset({S.new, S.more_information_required}), S.under_investigation, "cases:review"),
    "submit_for_review": Transition(frozenset({S.under_investigation}), S.awaiting_human_review, "cases:review"),
    "approve": Transition(frozenset({S.awaiting_human_review}), S.closed, "cases:review", needs_outcome=True),
    "request_information": Transition(frozenset({S.under_investigation, S.awaiting_human_review}),
                                      S.more_information_required, "cases:review"),
    "escalate": Transition(frozenset({S.under_investigation, S.awaiting_human_review, S.more_information_required}),
                           S.escalated, "cases:review"),
    "resolve_escalation": Transition(frozenset({S.escalated}), S.closed, "cases:close_escalated", needs_outcome=True),
    "return_to_investigation": Transition(frozenset({S.escalated}), S.under_investigation, "cases:close_escalated"),
    "add_note": Transition(frozenset(S), None, "cases:review"),
    "assign_to_me": Transition(frozenset(S) - {S.closed}, None, "cases:review"),
}


class WorkflowError(ValueError):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def can_view(user: User, inv: Investigation) -> bool:
    """Analysts see unassigned cases and their own; other roles see all."""
    return user.has_permission("cases:read_all") or inv.assigned_to in (None, user.id)


def available_actions(user: User, inv: Investigation) -> list[str]:
    actions = []
    for name, t in TRANSITIONS.items():
        if inv.status in t.allowed_from and user.has_permission(t.permission) and _role_allows(user, inv, name):
            if name == "assign_to_me" and inv.assigned_to == user.id:
                continue
            actions.append(name)
    return actions


def _role_allows(user: User, inv: Investigation, action: str) -> bool:
    # Analysts may not approve high-risk cases; those need a senior reviewer.
    if action == "approve" and inv.risk_category == "high":
        return user.has_permission("cases:close_escalated")
    return True


def apply_action(session: Session, inv: Investigation, user: User, action: str, reason: str,
                 notes: str | None = None, outcome: str | None = None) -> ReviewerAction:
    t = TRANSITIONS.get(action)
    if t is None:
        raise WorkflowError(f"Unknown action: {action}", 422)
    if not user.has_permission(t.permission):
        raise WorkflowError(f"Action '{action}' requires permission {t.permission}", 403)
    if inv.status not in t.allowed_from:
        raise WorkflowError(f"Cannot '{action}' a case in status '{inv.status.value}'")
    if not _role_allows(user, inv, action):
        raise WorkflowError("High-risk cases must be approved by a senior reviewer", 403)
    if not reason or not reason.strip():
        raise WorkflowError("A reason is required for every review action", 422)
    if t.needs_outcome and outcome not in OUTCOMES:
        raise WorkflowError(f"outcome must be one of {sorted(OUTCOMES)}", 422)

    previous = inv.status
    now = datetime.now(UTC)
    if t.to is not None:
        inv.status = t.to
    if action == "assign_to_me" or (inv.assigned_to is None and t.to is not None):
        inv.assigned_to = user.id
    if t.to == S.closed:
        inv.closed_at, inv.outcome = now, outcome

    if action == "escalate":
        session.add(Escalation(investigation_id=inv.id, reason=reason.strip(), raised_by=user.id,
                               due_at=now + timedelta(hours=get_settings().escalation_sla_hours)))
    if action in ("resolve_escalation", "return_to_investigation"):
        esc = session.scalar(select(Escalation).where(Escalation.investigation_id == inv.id, Escalation.status == "open"))
        if esc:
            esc.status, esc.resolved_at, esc.resolution = "resolved", now, f"{action}: {reason.strip()}"
            esc.assigned_to = esc.assigned_to or user.id

    record = ReviewerAction(investigation_id=inv.id, reviewer_id=user.id, action=action, reason=reason.strip(),
                            notes=notes, outcome=outcome, previous_status=previous.value, new_status=inv.status.value)
    session.add(record)
    session.flush()
    append_event(session, event_type=f"review.{action}", entity_type="investigation", entity_id=inv.case_ref,
                 actor_id=user.id, payload={"from": previous.value, "to": inv.status.value, "outcome": outcome,
                                            "reason": reason.strip()[:500]})
    return record
