"""Deterministic checks applied to the LLM's report. The model cannot bypass them.

1. Citation validation - every ref must exist in this run's evidence registry;
   quotes from POL:/EVD: passages must appear verbatim in that passage;
   numbers in a finding must appear in the evidence it cites.
2. Policy guardrails - the recommendation is overridden where internal policy
   requires a different route (e.g. escalation). Overrides are recorded.
3. Coverage indicators - how much of the report is supported by evidence.
   These measure grounding, NOT the probability that the AI is correct.
"""

import re
from dataclasses import dataclass

from app.agent.registry import EvidenceRegistry
from app.agent.schemas import InvestigationReport
from app.rag.citations import normalize

_NUM = re.compile(r"(?<![\w:-])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{3,})(?![\w-])")


@dataclass
class Check:
    section: str
    item_index: int
    ref: str
    valid: bool
    reason: str
    detail: str | None = None


def _numbers(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(text):
        v = float(m.replace(",", ""))
        if 1900 <= v <= 2100 and "." not in m and "," not in m:
            continue  # looks like a year
        out.append(v)
    return out


def _num_supported(v: float, pool: list[float]) -> bool:
    return any(abs(v - p) <= max(0.01, abs(p) * 0.005) for p in pool)


def check_report(report: InvestigationReport, reg: EvidenceRegistry) -> tuple[list[Check], dict[str, list[int]]]:
    """Returns all checks and, per section, the indexes of items that FAILED validation."""
    checks: list[Check] = []
    failed: dict[str, list[int]] = {"finding": [], "risk_indicator": [], "policy": [], "recommendation": []}

    def refs_ok(section: str, i: int, refs: list[str], quote: str | None) -> bool:
        ok = True
        quote_matched = quote is None
        for r in refs:
            ev = reg.get(r)
            if ev is None:
                checks.append(Check(section, i, r, False, "unknown_ref", "Reference was not returned by any tool in this run"))
                ok = False
                continue
            if quote and ev.text is not None and normalize(quote) in normalize(ev.text):
                quote_matched = True
                checks.append(Check(section, i, r, True, "quote_verified"))
            else:
                checks.append(Check(section, i, r, True, "ref_exists"))
        if quote and not quote_matched:
            checks.append(Check(section, i, ",".join(refs), False, "quote_not_in_source",
                                f"Quoted text not found verbatim in the cited passages: {quote[:120]}"))
            ok = False
        return ok

    for i, f in enumerate(report.findings):
        ok = refs_ok("finding", i, f.refs, f.quote)
        pool = [n for r in f.refs if (ev := reg.get(r)) for n in ev.numbers()]
        for v in _numbers(f.statement):
            if not _num_supported(v, pool):
                checks.append(Check("finding", i, ",".join(f.refs), False, "number_not_in_cited_evidence",
                                    f"{v:g} does not appear in the cited evidence"))
                ok = False
            else:
                checks.append(Check("finding", i, ",".join(f.refs), True, "number_verified", f"{v:g}"))
        if not ok:
            failed["finding"].append(i)
    for i, r in enumerate(report.risk_indicators):
        if not refs_ok("risk_indicator", i, r.refs, None):
            failed["risk_indicator"].append(i)
    for i, p in enumerate(report.policy_references):
        if not p.ref.startswith("POL:"):
            checks.append(Check("policy", i, p.ref, False, "not_a_policy_ref"))
            failed["policy"].append(i)
        elif not refs_ok("policy", i, [p.ref], p.quote):
            failed["policy"].append(i)
    if not refs_ok("recommendation", 0, report.reviewer_recommendation.refs, None):
        failed["recommendation"].append(0)
    return checks, failed


def apply_guardrails(report: InvestigationReport, *, risk_category: str, rule_ids: set[str],
                     missing_kyc: list[str], findings_supported: float) -> list[dict]:
    """Deterministic policy constraints on the recommendation. Mutates `report` and returns what changed."""
    rec = report.reviewer_recommendation
    applied: list[dict] = []

    def override(to: str, outcome: str | None, rule: str, reason: str) -> None:
        applied.append({"rule": rule, "reason": reason, "from": rec.suggested_action, "to": to,
                        "from_outcome": rec.suggested_outcome, "to_outcome": outcome})
        rec.suggested_action, rec.suggested_outcome = to, outcome  # type: ignore[assignment]

    if rec.suggested_action == "approve" and ({"WL-001", "TM-004"} & rule_ids):
        override("escalate", None, "ESC-PROC-003 §2",
                 "Watchlist or structuring indicators require escalation to a senior reviewer.")
    if rec.suggested_action == "approve" and risk_category == "high":
        override("escalate", None, "ESC-PROC-003 §2 / REV-PROC-005 §3",
                 "High-risk cases are not approved on an AI suggestion; senior review is required.")
    if rec.suggested_action == "approve" and missing_kyc and rec.suggested_outcome == "no_further_action":
        override("request_information", None, "CDD-POL-002 §3",
                 f"Required due-diligence information is missing ({', '.join(missing_kyc)}).")
    if rec.suggested_action == "approve" and findings_supported < 0.5:
        override("request_information", None, "DOC-STD-004 §3",
                 "Less than half of the AI findings are supported by verified evidence.")
    if rec.suggested_action != "approve" and rec.suggested_outcome is not None:
        rec.suggested_outcome = None  # outcomes only accompany an approval
    return applied
