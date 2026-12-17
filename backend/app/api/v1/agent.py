"""AI investigation runs: start, list, full trace, and reviewer feedback on the AI output."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.investigations import get_visible_case
from app.audit.writer import append_event
from app.db import get_db
from app.jobs.deps import JobRunnerDep
from app.llm.provider import llm_configured
from app.models.agent import AgentReview, AgentRun, AgentStep, CitationCheckRecord
from app.models.auth import User
from app.models.documents import LlmCall
from app.models.cases import Investigation
from app.security.deps import require_permission
from app.security.rate_limit import enforce_llm_limit
from app.services import workflow
from app.agent.runner import create_run

router = APIRouter(tags=["agent"])
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_permission("cases:read"))]
Reviewer = Annotated[User, Depends(require_permission("cases:review"))]


def _run_summary(r: AgentRun) -> dict:
    rec = (r.report or {}).get("reviewer_recommendation") or {}
    return {"id": r.id, "status": r.status, "model": r.model, "prompt_version": r.prompt_version,
            "started_by": r.starter.full_name if r.starter else None, "created_at": r.created_at,
            "started_at": r.started_at, "finished_at": r.finished_at, "tool_call_count": r.tool_call_count,
            "error": r.error, "suggested_action": rec.get("suggested_action"),
            "invalid_citations": (r.coverage or {}).get("invalid_citations")}


def _get_run(db: Session, user: User, run_id: int) -> tuple[AgentRun, Investigation]:
    run = db.get(AgentRun, run_id)
    inv = db.get(Investigation, run.investigation_id) if run else None
    if run is None or inv is None or not workflow.can_view(user, inv):
        raise HTTPException(404, "Run not found")
    return run, inv


@router.post("/investigations/{case_ref}/agent-runs", status_code=202)
def start_run(case_ref: str, db: DB, user: Reviewer, runner: JobRunnerDep) -> dict:
    inv = get_visible_case(db, user, case_ref)
    enforce_llm_limit(user.id)
    if not llm_configured():
        raise HTTPException(503, "The language model is not configured (GEMINI_API_KEY).")
    try:
        run = create_run(db, inv, user)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    db.commit()
    run.job_id = str(runner.submit("agent.investigate", {"run_id": run.id}, created_by=user.id))
    db.commit()
    return _run_summary(run)


@router.get("/investigations/{case_ref}/agent-runs")
def list_runs(case_ref: str, db: DB, user: Reader) -> list[dict]:
    inv = get_visible_case(db, user, case_ref)
    runs = db.scalars(select(AgentRun).where(AgentRun.investigation_id == inv.id).order_by(AgentRun.id.desc()).limit(20)).all()
    return [_run_summary(r) for r in runs]


@router.get("/agent/runs/{run_id}")
def get_run(run_id: int, db: DB, user: Reader) -> dict:
    run, inv = _get_run(db, user, run_id)
    steps = db.scalars(select(AgentStep).where(AgentStep.run_id == run.id).order_by(AgentStep.seq)).all()
    checks = db.scalars(select(CitationCheckRecord).where(CitationCheckRecord.run_id == run.id).order_by(CitationCheckRecord.id)).all()
    calls = db.scalars(select(LlmCall).where(LlmCall.agent_run_id == run.id).order_by(LlmCall.id)).all()
    reviews = db.scalars(select(AgentReview).where(AgentReview.run_id == run.id).order_by(AgentReview.id)).all()
    # Resolve references the report may cite into links the UI can open.
    links: dict[str, dict] = {}
    for s in steps:
        for ref in s.evidence_refs or []:
            links.setdefault(ref, {})
    rep = run.report or {}
    for section in ("findings", "risk_indicators"):
        for item in rep.get(section, []):
            for ref in item.get("refs", []):
                links.setdefault(ref.strip(), {})
    for p in rep.get("policy_references", []):
        links.setdefault(p.get("ref", "").strip(), {})
    for ref in (rep.get("reviewer_recommendation") or {}).get("refs", []):
        links.setdefault(ref.strip(), {})
    from app.models.documents import Document, DocumentChunk

    chunk_ids = [int(r.split(":")[1]) for r in links if r.startswith(("POL:", "EVD:")) and r.split(":")[1].isdigit()]
    if chunk_ids:
        for cid, uuid, title, page, section in db.execute(
                select(DocumentChunk.id, Document.doc_uuid, Document.title, DocumentChunk.page_number, DocumentChunk.section)
                .join(Document, Document.id == DocumentChunk.document_id).where(DocumentChunk.id.in_(chunk_ids))).all():
            for p in ("POL", "EVD"):
                if f"{p}:{cid}" in links:
                    links[f"{p}:{cid}"] = {"type": "chunk", "document_uuid": uuid, "chunk_id": cid, "title": title,
                                           "page": page, "section": section}
    for ref in links:
        if ref.startswith("TXN:"):
            links[ref] = {"type": "transaction", "external_id": ref[4:]}
        elif ref.startswith("IND:"):
            links[ref] = {"type": "indicator", "id": ref[4:]}
    return {
        **_run_summary(run), "case_ref": inv.case_ref, "report": run.report, "coverage": run.coverage,
        "guardrails": run.guardrails, "links": links,
        "steps": [{"seq": s.seq, "node": s.node, "kind": s.kind, "tool_name": s.tool_name, "requested_by": s.requested_by,
                   "args": s.args, "result": s.result, "evidence_refs": s.evidence_refs, "status": s.status,
                   "error": s.error, "duration_ms": s.duration_ms, "created_at": s.created_at} for s in steps],
        "citation_checks": [{"section": c.section, "item_index": c.item_index, "ref": c.ref, "valid": c.valid,
                             "reason": c.reason, "detail": c.detail} for c in checks],
        "llm_calls": [{"id": c.id, "model": c.model, "input_tokens": c.input_tokens, "output_tokens": c.output_tokens,
                       "latency_ms": c.latency_ms, "status": c.status, "error": c.error, "created_at": c.created_at} for c in calls],
        "reviews": [{"verdict": r.verdict, "note": r.note, "reviewer": r.reviewer.full_name, "created_at": r.created_at}
                    for r in reviews],
    }


class ReviewIn(BaseModel):
    verdict: Literal["useful", "partially_useful", "incorrect"]
    note: str = Field(min_length=5, max_length=2000)


@router.post("/agent/runs/{run_id}/review")
def review_run(run_id: int, body: ReviewIn, db: DB, user: Reviewer) -> dict:
    """Record a human's assessment of the AI output. This does NOT act on the case;
    case decisions go through /investigations/{ref}/actions with their own authorization."""
    run, inv = _get_run(db, user, run_id)
    if run.status not in ("awaiting_review", "reviewed"):
        raise HTTPException(409, "Only completed runs can be reviewed.")
    db.add(AgentReview(run_id=run.id, reviewer_id=user.id, verdict=body.verdict, note=body.note))
    run.status = "reviewed"
    append_event(db, event_type="agent.output_reviewed", entity_type="investigation", entity_id=inv.case_ref,
                 actor_id=user.id, payload={"run_id": run.id, "verdict": body.verdict, "note": body.note})
    db.commit()
    return {"ok": True}
