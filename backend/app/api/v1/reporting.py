"""Report export, execution histories for auditors, and the retention purge trigger."""

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.investigations import get_visible_case
from app.audit.writer import append_event
from app.db import get_db
from app.jobs.deps import JobRunnerDep
from app.models.agent import AgentRun, AgentStep
from app.models.cases import Investigation
from app.models.documents import LlmCall
from app.models.auth import User
from app.security.deps import require_permission
from app.services.reports import build_report, render_pdf

router = APIRouter(tags=["reporting"])
DB = Annotated[Session, Depends(get_db)]
Auditor = Annotated[User, Depends(require_permission("audit:read"))]
Limit = Annotated[int, Query(ge=1, le=200)]


@router.get("/investigations/{case_ref}/report")
def export_report(case_ref: str, db: DB, user: Annotated[User, Depends(require_permission("cases:read"))],
                  format: Literal["json", "pdf"] = "json") -> Response:
    inv = get_visible_case(db, user, case_ref)
    rep = build_report(db, inv, user)
    append_event(db, event_type="report.exported", entity_type="investigation", entity_id=inv.case_ref,
                 actor_id=user.id, payload={"format": format, "content_sha256": rep["export"]["content_sha256"]})
    db.commit()
    name = f"{inv.case_ref}-report.{format}"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    if format == "pdf":
        return Response(render_pdf(rep), media_type="application/pdf", headers=headers)
    return Response(json.dumps(rep, indent=2, default=str), media_type="application/json", headers=headers)


@router.get("/reporting/tool-executions")
def tool_executions(db: DB, _u: Auditor, limit: Limit = 50) -> list[dict]:
    rows = db.execute(select(AgentStep, AgentRun.id, Investigation.case_ref)
                      .join(AgentRun, AgentRun.id == AgentStep.run_id)
                      .join(Investigation, Investigation.id == AgentRun.investigation_id)
                      .where(AgentStep.kind == "tool").order_by(AgentStep.id.desc()).limit(limit)).all()
    return [{"id": s.id, "run_id": rid, "case_ref": ref, "tool": s.tool_name, "requested_by": s.requested_by,
             "status": s.status, "duration_ms": s.duration_ms, "evidence_refs": len(s.evidence_refs or []),
             "error": s.error, "created_at": s.created_at} for s, rid, ref in rows]


@router.get("/reporting/llm-calls")
def llm_calls(db: DB, _u: Auditor, limit: Limit = 50) -> list[dict]:
    calls = db.scalars(select(LlmCall).order_by(LlmCall.id.desc()).limit(limit)).all()
    return [{"id": c.id, "purpose": c.purpose, "model": c.model, "agent_run_id": c.agent_run_id,
             "input_tokens": c.input_tokens, "output_tokens": c.output_tokens, "latency_ms": c.latency_ms,
             "status": c.status, "error": c.error, "created_at": c.created_at} for c in calls]


@router.get("/reporting/agent-runs")
def agent_runs(db: DB, _u: Auditor, limit: Limit = 50) -> list[dict]:
    rows = db.execute(select(AgentRun, Investigation.case_ref).join(Investigation, Investigation.id == AgentRun.investigation_id)
                      .order_by(AgentRun.id.desc()).limit(limit)).all()
    return [{"id": r.id, "case_ref": ref, "status": r.status, "model": r.model, "tool_call_count": r.tool_call_count,
             "invalid_citations": (r.coverage or {}).get("invalid_citations"),
             "suggested_action": ((r.report or {}).get("reviewer_recommendation") or {}).get("suggested_action"),
             "guardrails": len(r.guardrails or []), "created_at": r.created_at, "finished_at": r.finished_at}
            for r, ref in rows]


@router.post("/admin/retention/purge", status_code=202)
def retention_purge(db: DB, user: Annotated[User, Depends(require_permission("admin:manage"))],
                    runner: JobRunnerDep) -> dict:
    append_event(db, event_type="retention.purge_requested", entity_type="system", entity_id="documents",
                 actor_id=user.id, payload={})
    db.commit()
    return {"job_id": str(runner.submit("documents.retention_purge", {}, created_by=user.id))}
