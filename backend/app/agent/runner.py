"""Creates agent runs and executes them (as background jobs)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import build_graph
from app.agent.prompts import PROMPT_VERSION
from app.agent.tools import ToolContext
from app.audit.writer import append_event
from app.llm.base import LLMError
from app.llm.provider import get_llm
from app.models.agent import AgentRun, AgentStep
from app.models.auth import User
from app.models.cases import Investigation


def create_run(session: Session, inv: Investigation, user: User) -> AgentRun:
    active = session.scalar(select(AgentRun).where(AgentRun.investigation_id == inv.id,
                                                   AgentRun.status.in_(["queued", "running"])))
    if active is not None:
        raise ValueError(f"An AI investigation is already running for {inv.case_ref} (run {active.id}).")
    run = AgentRun(investigation_id=inv.id, started_by=user.id, status="queued", prompt_version=PROMPT_VERSION)
    session.add(run)
    session.flush()
    append_event(session, event_type="agent.run_requested", entity_type="investigation", entity_id=inv.case_ref,
                 actor_id=user.id, payload={"run_id": run.id})
    return run


def execute_run(session: Session, run_id: int) -> dict:
    run = session.get(AgentRun, run_id)
    if run is None or run.status != "queued":
        return {"skipped": True}
    inv = session.get(Investigation, run.investigation_id)
    user = session.get(User, run.started_by)
    assert inv is not None and user is not None
    run.status, run.started_at = "running", datetime.now(UTC)
    session.commit()
    try:
        llm = get_llm()
        run.model = llm.model
        session.commit()
        ctx = ToolContext(session=session, inv=inv, user=user)
        final = build_graph(ctx, run, llm).invoke({})
        run = session.get(AgentRun, run_id)
        assert run is not None
        run.model = llm.model  # the model that finished the run (may be the fallback)
        run.report, run.coverage, run.guardrails = final["report"], final["coverage"], final.get("guardrails", [])
        run.tool_call_count = final.get("tool_calls", 0)
        run.status, run.finished_at = "awaiting_review", datetime.now(UTC)
        rec = final["report"]["reviewer_recommendation"]
        append_event(session, event_type="agent.run_completed", entity_type="investigation", entity_id=inv.case_ref,
                     payload={"run_id": run.id, "model": run.model, "suggested_action": rec["suggested_action"],
                              "suggested_outcome": rec.get("suggested_outcome"),
                              "invalid_citations": final["coverage"]["invalid_citations"],
                              "guardrails": [g["rule"] for g in run.guardrails]})
        session.commit()
        return {"run_id": run.id, "status": run.status, "suggested_action": rec["suggested_action"]}
    except Exception as e:
        session.rollback()
        run = session.get(AgentRun, run_id)
        assert run is not None
        msg = str(e) if isinstance(e, LLMError) else f"{type(e).__name__}: {str(e)[:500]}"
        run.status, run.error, run.finished_at = "failed", msg[:2000], datetime.now(UTC)
        seq = (session.scalar(select(AgentStep.seq).where(AgentStep.run_id == run_id).order_by(AgentStep.seq.desc()).limit(1)) or 0) + 1
        session.add(AgentStep(run_id=run_id, seq=seq, node="run", kind="node", status="error", error=msg[:2000]))
        append_event(session, event_type="agent.run_failed", entity_type="investigation", entity_id=inv.case_ref,
                     payload={"run_id": run_id, "error": msg[:300]})
        session.commit()
        raise
