"""The investigation workflow as a LangGraph state machine.

    intake -> gather_context --(watchlist indicator?)--> watchlist_check --> policy_retrieval
                              \\------------(no)----------------------------/
    policy_retrieval -> analysis (LLM tool loop) -> evaluate_evidence
    evaluate_evidence --(case documents exist but none retrieved, 1st pass)--> analysis
                      \\--(otherwise)--> report -> validate -> human_review -> END

Deterministic nodes guarantee a minimum evidence base (profile, baseline,
anomalies, the policy text for each triggered rule) regardless of what the
model chooses. The LLM decides which additional tools to call in `analysis`
and writes the report; `validate` checks every claim; `human_review` hands
the result to a person. No node can change the case.
"""

import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError
from sqlalchemy import func, or_, select

from app.agent.prompts import ANALYSIS_SYSTEM, REPORT_SYSTEM
from app.agent.registry import Evidence
from app.agent.schemas import InvestigationReport
from app.agent.tools import REPORT_TOOL, TOOLS, AnomalyArgs, BaselineArgs, NoArgs, RetrievalArgs, ToolContext, json_safe
from app.agent.validation import apply_guardrails, check_report
from app.config import get_settings
from app.llm.base import CallMeta, LLMClient, ToolCallRequest, ToolSpec, compact
from app.models.agent import AgentRun, AgentStep, CitationCheckRecord
from app.models.cases import RiskIndicator
from app.models.documents import Document, EvidenceRecord


class InvestigationState(TypedDict, total=False):
    case: dict
    rule_ids: list[str]
    has_ml: bool
    missing_kyc: list[str]
    tool_calls: int
    analysis_rounds: int
    analysis_note: str
    evidence_docs_available: int
    report: dict
    guardrails: list
    coverage: dict
    status: str


class Tracer:
    """Persists each step immediately (own commit) so the UI can follow a run live."""

    def __init__(self, ctx: ToolContext, run: AgentRun) -> None:
        self.ctx, self.run, self.seq = ctx, run, 0

    def step(self, node: str, kind: str, *, tool: str | None = None, by: str | None = None, args: dict | None = None,
             result: Any = None, refs: list[str] | None = None, status: str = "ok", error: str | None = None,
             started: float | None = None) -> None:
        self.seq += 1
        res = json_safe(result) if result is not None else None
        if res is not None and len(str(res)) > 20000:
            res = {"truncated": True, "preview": str(res)[:20000]}
        self.ctx.session.add(AgentStep(
            run_id=self.run.id, seq=self.seq, node=node, kind=kind, tool_name=tool, requested_by=by,
            args=json_safe(args) if args is not None else None, result=res if isinstance(res, dict) else ({"value": res} if res is not None else None),
            evidence_refs=refs or [], status=status, error=error,
            duration_ms=int((time.monotonic() - started) * 1000) if started else 0,
        ))
        self.ctx.session.commit()


def _refs_in(result: Any) -> list[str]:
    found: list[str] = []

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            r = v.get("ref")
            if isinstance(r, str):
                found.append(r)
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and v[:4] in ("TXN:", "IND:", "POL:", "EVD:", "MET:"):
            found.append(v)

    walk(result)
    return list(dict.fromkeys(found))


def execute_tool(ctx: ToolContext, tracer: Tracer, node: str, name: str, raw_args: dict, by: str) -> dict:
    """Validate arguments, run the tool, record the step. Errors are returned to the caller as data."""
    t0 = time.monotonic()
    tool = TOOLS.get(name)
    if tool is None:
        err = f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}"
        tracer.step(node, "tool", tool=name, by=by, args=raw_args, status="rejected", error=err, started=t0)
        return {"error": err}
    try:
        args = tool.args.model_validate(raw_args or {})
    except ValidationError as e:
        err = "Invalid arguments: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        tracer.step(node, "tool", tool=name, by=by, args=raw_args, status="rejected", error=err, started=t0)
        return {"error": err}
    try:
        result = tool.fn(ctx, args)
    except Exception as e:  # a tool failure must not crash the run
        ctx.session.rollback()
        err = f"{type(e).__name__}: {str(e)[:300]}"
        tracer.step(node, "tool", tool=name, by=by, args=args.model_dump(mode="json"), status="error", error=err, started=t0)
        return {"error": err}
    tracer.step(node, "tool", tool=name, by=by, args=args.model_dump(mode="json"), result=result,
                refs=_refs_in(result), started=t0)
    return json_safe(result)


def _registry_digest(ctx: ToolContext, limit_chars: int = 40000) -> str:
    """Compact listing of every registered reference for the report prompt."""
    lines = []
    for ev in ctx.registry.items.values():
        if ev.text is not None:
            lines.append(f"[{ev.ref}] {ev.label}\n<source untrusted=\"true\">\n{ev.text}\n</source>")
        else:
            lines.append(f"[{ev.ref}] {ev.label}: {compact(ev.data, 900)}")
    out = "\n".join(lines)
    return out[:limit_chars]


def build_graph(ctx: ToolContext, run: AgentRun, llm: LLMClient):
    tracer = Tracer(ctx, run)
    settings = get_settings()
    meta = CallMeta(purpose="agent", user_id=ctx.user.id, investigation_id=ctx.inv.id, agent_run_id=run.id)

    def wf_tool(node: str, name: str, args) -> dict:
        return execute_tool(ctx, tracer, node, name, args.model_dump(mode="json"), "workflow")

    # ---------------------------------------------------------------- nodes
    def intake(state: InvestigationState) -> InvestigationState:
        t0 = time.monotonic()
        inv = ctx.inv
        inds = ctx.session.scalars(select(RiskIndicator).where(RiskIndicator.investigation_id == inv.id)
                                   .order_by(RiskIndicator.severity, RiskIndicator.id)).all()
        from app.models.monitoring import Transaction  # local import keeps the module graph simple

        from app.agent.tools import _txn_rows
        from app.models.monitoring import Counterparty

        txn_ids = [i.transaction_id for i in inds if i.transaction_id]
        ext = dict(ctx.session.execute(select(Transaction.id, Transaction.external_id).where(Transaction.id.in_(txn_ids))).all())
        # The transactions behind each indicator are part of the case record: register them
        # so the report can cite them even if the model never re-fetches them.
        _txn_rows(ctx, select(Transaction, Counterparty).join(Counterparty, Counterparty.id == Transaction.counterparty_id)
                  .where(Transaction.id.in_(txn_ids)))
        for i in inds:
            ev_data = dict(i.evidence or {})
            cfg = ev_data.get("rule_config") or {}
            if "band_lower_fraction" in cfg and "reporting_threshold" in cfg and "band_lower_bound" not in ev_data:
                # Derived deterministically here so the report can cite the band without computing it.
                ev_data["band_lower_bound"] = round(cfg["reporting_threshold"] * cfg["band_lower_fraction"], 2)
            ctx.registry.add(Evidence(f"IND:{i.id}", "indicator", f"{i.rule_id or 'ML'} {i.title}",
                                      {"source": i.source, "rule_id": i.rule_id, "severity": i.severity, "detail": i.detail,
                                       "transaction": f"TXN:{ext[i.transaction_id]}" if i.transaction_id in ext else None,
                                       **{k: v for k, v in ev_data.items() if k != "explanation"}},
                                      # The stored indicator text is quotable, so a quote of it can be verified.
                                      text=f"{i.title}. {i.detail}",
                                      link={"type": "indicator", "id": i.id}))
        rule_ids = sorted({i.rule_id for i in inds if i.rule_id})
        docs = ctx.session.scalar(select(func.count()).select_from(Document).where(
            Document.deleted_at.is_(None), Document.status == "indexed",
            or_(Document.id.in_(select(EvidenceRecord.document_id).where(EvidenceRecord.investigation_id == inv.id)),
                (Document.access_scope == "customer") & (Document.customer_id == inv.customer_id)))) or 0
        case = {"case_ref": inv.case_ref, "review_type": inv.review_type, "risk_category": inv.risk_category,
                "priority_score": inv.priority_score, "status": inv.status.value, "title": inv.title,
                "detection_window": [d.date().isoformat() if d else None for d in ctx.window],
                "indicators": [{"ref": f"IND:{i.id}", "rule": i.rule_id or "ML", "severity": i.severity, "title": i.title,
                                "transaction": f"TXN:{ext[i.transaction_id]}" if i.transaction_id in ext else None}
                               for i in inds[:40]],
                "indicator_count": len(inds)}
        tracer.step("intake", "node", result={"indicators": len(inds), "rules": rule_ids,
                                             "ml_flags": sum(i.source == "ml" for i in inds),
                                             "case_documents_available": docs},
                    refs=[f"IND:{i.id}" for i in inds[:40]], started=t0)
        return {"case": case, "rule_ids": rule_ids, "has_ml": any(i.source == "ml" for i in inds),
                "tool_calls": 0, "analysis_rounds": 0, "evidence_docs_available": docs}

    def gather_context(state: InvestigationState) -> InvestigationState:
        prof = wf_tool("gather_context", "get_customer_profile", NoArgs())
        wf_tool("gather_context", "calculate_customer_baseline", BaselineArgs())
        if state.get("has_ml"):
            wf_tool("gather_context", "detect_anomalies", AnomalyArgs(limit=8))
        return {"missing_kyc": prof.get("missing_kyc_fields", []) or []}

    def watchlist_check(state: InvestigationState) -> InvestigationState:
        wf_tool("watchlist_check", "perform_synthetic_watchlist_check", NoArgs())
        return {}

    def policy_retrieval(state: InvestigationState) -> InvestigationState:
        from app.rules.definitions import DEFAULT_RULES

        names = {r["id"]: r["name"] for r in DEFAULT_RULES}
        for rid in state.get("rule_ids", [])[:6]:
            wf_tool("policy_retrieval", "retrieve_compliance_policy",
                    RetrievalArgs(query=f"rule {rid} {names.get(rid, '')} review requirement", limit=2))
        if state.get("risk_category") == "high" or ctx.inv.risk_category == "high":
            wf_tool("policy_retrieval", "retrieve_compliance_policy",
                    RetrievalArgs(query="mandatory escalation high risk case analyst approval", limit=2))
        return {}

    def analysis(state: InvestigationState) -> InvestigationState:
        t0 = time.monotonic()
        rounds = state.get("analysis_rounds", 0) + 1
        budget = settings.agent_max_tool_calls - state.get("tool_calls", 0)
        specs = [ToolSpec(t.name, t.description, t.args.model_json_schema()) for t in TOOLS.values()]
        prompt = (f"Case under review:\n{compact(state['case'], 8000)}\n\n"
                  f"Evidence gathered so far (reference: summary):\n{_registry_digest(ctx, 15000)}\n\n"
                  f"Case documents available for this case/customer: {state.get('evidence_docs_available', 0)}.\n"
                  f"You may make up to {budget} more tool calls.")
        if rounds > 1:
            prompt += ("\n\nNOTE: documents are attached to this case but none were retrieved yet. "
                       "Use retrieve_investigation_evidence before finishing.")
        conv = llm.start_conversation(system=ANALYSIS_SYSTEM, prompt=prompt, tools=specs, meta=meta)
        calls, note = state.get("tool_calls", 0), ""
        while True:
            turn = conv.next_turn()
            tracer.step("analysis", "llm", by="llm",
                        result={"requested_tools": [c.name for c in turn.tool_calls], "text": (turn.text or "")[:2000]})
            if not turn.tool_calls:
                note = turn.text or ""
                break
            results: list[tuple[ToolCallRequest, dict]] = []
            for c in turn.tool_calls:
                if calls >= settings.agent_max_tool_calls:
                    tracer.step("analysis", "tool", tool=c.name, by="llm", args=c.args, status="rejected",
                                error="Tool-call budget exhausted")
                    results.append((c, {"error": "Tool-call budget exhausted. Finish with your note."}))
                    continue
                calls += 1
                results.append((c, execute_tool(ctx, tracer, "analysis", c.name, c.args, "llm")))
            conv.add_tool_results([(c, {"result": compact(r, 12000)}) for c, r in results])
            if calls >= settings.agent_max_tool_calls and all("error" in r for _, r in results[-1:]):
                note = "Tool budget exhausted."
                break
        tracer.step("analysis", "node", result={"round": rounds, "tool_calls_total": calls}, started=t0)
        return {"tool_calls": calls, "analysis_rounds": rounds, "analysis_note": note}

    def evaluate_evidence(state: InvestigationState) -> InvestigationState:
        kinds: dict[str, int] = {}
        for ev in ctx.registry.items.values():
            kinds[ev.kind] = kinds.get(ev.kind, 0) + 1
        tracer.step("evaluate_evidence", "node", result={"registered_evidence": kinds,
                                                         "case_documents_available": state.get("evidence_docs_available", 0)})
        return {}

    def route_after_evaluation(state: InvestigationState) -> str:
        retrieved_docs = any(ev.kind == "evidence" for ev in ctx.registry.items.values())
        if (state.get("evidence_docs_available", 0) > 0 and not retrieved_docs
                and state.get("analysis_rounds", 0) < 2
                and state.get("tool_calls", 0) < settings.agent_max_tool_calls):
            return "analysis"
        return "report"

    def report(state: InvestigationState) -> InvestigationState:
        t0 = time.monotonic()
        prompt = (f"Case:\n{compact(state['case'], 8000)}\n\nAnalyst-assistant notes from the evidence-gathering step "
                  f"(not evidence; do not cite):\n{state.get('analysis_note', '')[:2000]}\n\n"
                  f"EVIDENCE REGISTRY (cite these references exactly):\n{_registry_digest(ctx)}")
        rep = llm.generate_json(system=REPORT_SYSTEM, prompt=prompt, schema=InvestigationReport, meta=meta)
        tracer.step("report", "tool", tool=REPORT_TOOL, by="workflow",
                    args={"registry_size": len(ctx.registry)}, result=rep.model_dump(), started=t0)
        return {"report": rep.model_dump()}

    def validate(state: InvestigationState) -> InvestigationState:
        t0 = time.monotonic()
        rep = InvestigationReport.model_validate(state["report"])
        checks, failed = check_report(rep, ctx.registry)
        for c in checks:
            ctx.session.add(CitationCheckRecord(run_id=run.id, section=c.section, item_index=c.item_index, ref=c.ref[:80],
                                                valid=c.valid, reason=c.reason, detail=c.detail))
        n_f = len(rep.findings)
        supported = (n_f - len(failed["finding"])) / n_f if n_f else 0.0
        # Indicator types addressed: a type counts if any valid finding cites one of its indicators or transactions.
        types_by_ref: dict[str, set[str]] = {}
        for ev in ctx.registry.items.values():
            if ev.kind == "indicator":
                t = ev.data.get("rule_id") or "ML"
                types_by_ref.setdefault(ev.ref, set()).add(t)
                if ev.data.get("transaction"):
                    types_by_ref.setdefault(ev.data["transaction"], set()).add(t)
        all_types = set(state.get("rule_ids", [])) | ({"ML"} if state.get("has_ml") else set())
        cited_types = {t for i, f in enumerate(rep.findings) if i not in failed["finding"]
                       for r in f.refs for t in types_by_ref.get(r.strip(), set())}
        cited_types |= {t for i, ri in enumerate(rep.risk_indicators) if i not in failed["risk_indicator"]
                        for r in ri.refs for t in types_by_ref.get(r.strip(), set())}
        num_checks = [c for c in checks if c.reason in ("number_verified", "number_not_in_cited_evidence")]
        n_p = len(rep.policy_references)
        coverage = {
            "findings_supported": {"value": round(supported, 3), "detail": f"{n_f - len(failed['finding'])} of {n_f} findings have only valid citations"},
            "indicator_coverage": {"value": round(len(cited_types & all_types) / len(all_types), 3) if all_types else None,
                                   "detail": f"{len(cited_types & all_types)} of {len(all_types)} indicator types addressed with evidence"},
            "policy_support": {"value": round((n_p - len(failed["policy"])) / n_p, 3) if n_p else 0.0,
                               "detail": f"{n_p - len(failed['policy'])} of {n_p} policy references verified verbatim"},
            "data_consistency": {"value": round(sum(c.valid for c in num_checks) / len(num_checks), 3) if num_checks else None,
                                 "detail": f"{sum(c.valid for c in num_checks)} of {len(num_checks)} figures match the cited evidence"},
            "invalid_citations": sum(not c.valid for c in checks),
            "note": "Evidence-coverage indicators. They measure how well the report is grounded, not the probability it is correct.",
        }
        guard = apply_guardrails(rep, risk_category=ctx.inv.risk_category, rule_ids=set(state.get("rule_ids", [])),
                                 missing_kyc=state.get("missing_kyc", []), findings_supported=supported)
        for g in guard:
            tracer.step("validate", "guardrail", result=g)
        out = rep.model_dump()
        out["_validation"] = {"failed": failed}
        # Snapshot of every cited reference so the UI can show exactly what each citation points at.
        cited = {r.strip() for f in rep.findings for r in f.refs} | {r.strip() for x in rep.risk_indicators for r in x.refs}
        cited |= {p.ref.strip() for p in rep.policy_references} | {r.strip() for r in rep.reviewer_recommendation.refs}
        out["_evidence"] = {r: {"kind": ev.kind, "label": ev.label, "data": ev.data, "link": ev.link,
                                "text": (ev.text or "")[:600] or None}
                            for r in sorted(cited) if (ev := ctx.registry.get(r))}
        tracer.step("validate", "node", result={"checks": len(checks), "invalid": coverage["invalid_citations"],
                                               "guardrails_applied": len(guard)}, started=t0)
        return {"report": out, "coverage": coverage, "guardrails": guard}

    def human_review(state: InvestigationState) -> InvestigationState:
        # The run stops here. Only an authenticated reviewer can act on the case,
        # through the workflow service; this node only records the hand-off.
        tracer.step("human_review", "node", result={
            "handoff": "Report ready for human review. The AI cannot change case status.",
            "suggested_action": state["report"]["reviewer_recommendation"]["suggested_action"]})
        return {"status": "awaiting_review"}

    # ---------------------------------------------------------------- wiring
    g = StateGraph(InvestigationState)
    for name, fn in [("intake", intake), ("gather_context", gather_context), ("watchlist_check", watchlist_check),
                     ("policy_retrieval", policy_retrieval), ("analysis", analysis),
                     ("evaluate_evidence", evaluate_evidence), ("report", report), ("validate", validate),
                     ("human_review", human_review)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_edge("intake", "gather_context")
    g.add_conditional_edges("gather_context",
                            lambda s: "watchlist_check" if "WL-001" in s.get("rule_ids", []) else "policy_retrieval",
                            {"watchlist_check": "watchlist_check", "policy_retrieval": "policy_retrieval"})
    g.add_edge("watchlist_check", "policy_retrieval")
    g.add_edge("policy_retrieval", "analysis")
    g.add_edge("analysis", "evaluate_evidence")
    g.add_conditional_edges("evaluate_evidence", route_after_evaluation, {"analysis": "analysis", "report": "report"})
    g.add_edge("report", "validate")
    g.add_edge("validate", "human_review")
    g.add_edge("human_review", END)
    return g.compile()
