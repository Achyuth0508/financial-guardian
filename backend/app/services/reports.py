"""Investigation report export (JSON and PDF).

The report is assembled only from stored records: case data, deterministic
indicators, the latest AI run (with its citation checks), human actions and
the case's audit events. Nothing is generated at export time, so an exported
report can be reproduced from the database. A SHA-256 of the canonical JSON
is included so a recipient can confirm two exports are identical.
"""

import hashlib
import io
import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import AgentRun, CitationCheckRecord
from app.models.audit import AuditEvent
from app.models.auth import User
from app.models.cases import Escalation, Investigation, ReviewerAction, RiskIndicator
from app.models.documents import Document

DISCLAIMER = ("Synthetic demonstration data. This report supports a human compliance review; it is not a "
              "determination of wrongdoing. AI-generated content is labelled and was validated against stored "
              "evidence as described in the citation checks section.")


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() if v else None


def build_report(db: Session, inv: Investigation, exported_by: User) -> dict:
    indicators = db.scalars(select(RiskIndicator).where(RiskIndicator.investigation_id == inv.id)
                            .order_by(RiskIndicator.id)).all()
    actions = db.scalars(select(ReviewerAction).where(ReviewerAction.investigation_id == inv.id)
                         .order_by(ReviewerAction.id)).all()
    escalations = db.scalars(select(Escalation).where(Escalation.investigation_id == inv.id)
                             .order_by(Escalation.id)).unique().all()
    docs = db.scalars(select(Document).where(Document.investigation_id == inv.id, Document.deleted_at.is_(None))
                      .order_by(Document.id)).all()
    run = db.scalar(select(AgentRun).where(AgentRun.investigation_id == inv.id,
                                           AgentRun.status.in_(["awaiting_review", "reviewed"]))
                    .order_by(AgentRun.id.desc()).limit(1))
    checks = db.scalars(select(CitationCheckRecord).where(CitationCheckRecord.run_id == run.id)
                        .order_by(CitationCheckRecord.id)).all() if run else []
    events = db.scalars(select(AuditEvent).where(AuditEvent.entity_type == "investigation",
                                                 AuditEvent.entity_id == inv.case_ref,
                                                 # exports are logged but not part of the case record itself,
                                                 # so re-exporting an unchanged case gives the same content hash
                                                 AuditEvent.event_type != "report.exported")
                        .order_by(AuditEvent.id)).all()
    body = {
        "report_type": "investigation_report",
        "disclaimer": DISCLAIMER,
        "case": {"case_ref": inv.case_ref, "title": inv.title, "review_type": inv.review_type,
                 "status": inv.status.value, "outcome": inv.outcome, "risk_category": inv.risk_category,
                 "priority_score": round(inv.priority_score, 4),
                 "assigned_to": inv.assignee.full_name if inv.assignee else None,
                 "created_at": _iso(inv.created_at), "closed_at": _iso(inv.closed_at),
                 "detection_window": [_iso(inv.detection_window_start), _iso(inv.detection_window_end)]},
        "customer": {"reference": inv.customer.external_ref, "segment": inv.customer.segment},
        "indicators": [{"id": i.id, "source": i.source, "rule_id": i.rule_id, "severity": i.severity,
                        "title": i.title, "detail": i.detail} for i in indicators],
        "documents": [{"uuid": d.doc_uuid, "title": d.title, "type": d.document_type, "sha256": d.sha256,
                       "verification": d.verification_status, "injection_flags": len(d.injection_flags or [])}
                      for d in docs],
        "ai_investigation": None if run is None else {
            "run_id": run.id, "model": run.model, "prompt_version": run.prompt_version, "status": run.status,
            "finished_at": _iso(run.finished_at), "report": {k: v for k, v in (run.report or {}).items()
                                                             if not k.startswith("_")},
            "coverage": run.coverage, "guardrails": run.guardrails,
            "citation_checks": [{"section": c.section, "item": c.item_index, "ref": c.ref, "valid": c.valid,
                                 "reason": c.reason} for c in checks],
        },
        "human_actions": [{"at": _iso(a.created_at), "reviewer": a.reviewer.full_name, "action": a.action,
                           "from": a.previous_status, "to": a.new_status, "outcome": a.outcome,
                           "reason": a.reason, "notes": a.notes} for a in actions],
        "escalations": [{"reason": e.reason, "status": e.status, "due_at": _iso(e.due_at)} for e in escalations],
        "audit_trail": [{"id": e.id, "ts": _iso(e.ts), "event_type": e.event_type, "hash": e.hash} for e in events],
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return {**body, "export": {"exported_at": datetime.now(UTC).isoformat(), "exported_by": exported_by.full_name,
                               "content_sha256": hashlib.sha256(canonical.encode()).hexdigest()}}


def render_pdf(rep: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    ss = getSampleStyleSheet()
    h1, h2, p, small = ss["Title"], ss["Heading3"], ss["BodyText"], ss["BodyText"].clone("s", fontSize=7.5, leading=9)
    P = lambda t, s=p: Paragraph(escape(str(t if t is not None else "—")), s)  # noqa: E731

    def table(rows: list[list], widths: list[float]) -> Table:
        t = Table([[P(c, small) for c in r] for r in rows], colWidths=[w * mm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e2a44")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#8a94a8")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    c = rep["case"]
    out: list = [P(f"Investigation report {c['case_ref']}", h1), P(rep["disclaimer"], small), Spacer(1, 4 * mm),
                 table([["Field", "Value"], ["Title", c["title"]], ["Status", c["status"]], ["Outcome", c["outcome"]],
                        ["Risk category", c["risk_category"]], ["Priority score", c["priority_score"]],
                        ["Customer", f"{rep['customer']['reference']} ({rep['customer']['segment']})"],
                        ["Assigned to", c["assigned_to"]], ["Created", c["created_at"]]], [40, 130])]
    out += [P("Risk indicators (deterministic rules and ML anomaly scores)", h2),
            table([["Source", "Rule", "Severity", "Title"]] +
                  [[i["source"], i["rule_id"], i["severity"], i["title"]] for i in rep["indicators"]], [18, 22, 20, 110])]
    ai = rep["ai_investigation"]
    out.append(P("AI-assisted investigation (requires human review)", h2))
    if ai is None:
        out.append(P("No completed AI investigation run."))
    else:
        r = ai["report"]
        out += [P(f"Run #{ai['run_id']} · model {ai['model']} · prompt {ai['prompt_version']}", small),
                P(r.get("summary"))]
        out.append(table([["Finding", "Sources"]] + [[f["statement"], ", ".join(f["refs"])] for f in r.get("findings", [])],
                         [130, 40]))
        rec = r.get("reviewer_recommendation") or {}
        out += [Spacer(1, 2 * mm), P(f"Suggested action: {rec.get('suggested_action')} — {rec.get('rationale')}")]
        if ai["guardrails"]:
            out.append(P("Guardrails applied: " + "; ".join(g.get("reason", str(g)) for g in ai["guardrails"]), small))
        valid = sum(1 for x in ai["citation_checks"] if x["valid"])
        out.append(P(f"Citation checks: {valid}/{len(ai['citation_checks'])} valid. "
                     f"Coverage indicators are evidence measures, not a probability that the AI is correct.", small))
    out += [P("Human review actions", h2),
            table([["When", "Reviewer", "Action", "Status change", "Reason"]] +
                  [[a["at"], a["reviewer"], a["action"], f"{a['from']} → {a['to']}", a["reason"]]
                   for a in rep["human_actions"]], [32, 28, 25, 35, 50])]
    out += [P("Evidence documents", h2),
            table([["Title", "Type", "Verification", "SHA-256"]] +
                  [[d["title"], d["type"], d["verification"], d["sha256"][:16] + "…"] for d in rep["documents"]],
                  [70, 30, 25, 45])]
    out += [P("Audit trail", h2),
            table([["#", "Time", "Event", "Hash"]] +
                  [[e["id"], e["ts"], e["event_type"], e["hash"][:16] + "…"] for e in rep["audit_trail"]], [12, 45, 60, 53])]
    ex = rep["export"]
    out += [Spacer(1, 4 * mm), P(f"Exported {ex['exported_at']} by {ex['exported_by']} · content SHA-256 {ex['content_sha256']}", small)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=f"Investigation {c['case_ref']}",
                      leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm).build(out)
    return buf.getvalue()
