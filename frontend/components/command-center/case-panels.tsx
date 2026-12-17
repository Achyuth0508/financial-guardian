"use client";
/**
 * Panels that describe the currently selected case: AI summary, approval lane,
 * reviewer confidence. They receive the real case detail from the API.
 */
import { Bot, CheckCircle2, ExternalLink, Gauge, HelpCircle, Loader2, Play, Send, ShieldAlert, Sparkles, UserCheck, XCircle } from "lucide-react";
import { useCan } from "@/components/shell/session";
import Link from "next/link";
import { useState } from "react";
import { ACTION_TONE, CoverageMeters } from "@/components/agent/agent-report";
import { RunStatus } from "@/components/agent/investigation-ai-tab";
import { RefChip } from "@/components/agent/ref-chip";
import type { useAgentRuns } from "@/components/agent/use-agent";
import { ActionDialog } from "@/components/fg/action-dialog";
import { RiskBadge, SeverityBadge, SourceBadge, StatusBadge, Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { ACTION_LABEL, humanize } from "@/lib/format";
import type { CaseDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

type DetailState = { data: CaseDetail | null; error: string | null; loading: boolean; reload: () => void };
type Agent = ReturnType<typeof useAgentRuns>;

function CaseGate({ ref_, state, children }: { ref_: string | null; state: DetailState; children: (d: CaseDetail) => React.ReactNode }) {
  if (!ref_) return <Empty title="No case selected" detail="Select a case in the review queue." />;
  if (state.error) return <ErrorState message={state.error} onRetry={state.reload} className="m-3" />;
  if (!state.data || state.data.case.case_ref !== ref_) return <Loading />;
  return <>{children(state.data)}</>;
}

// -------------------------------------------------------- B. AI summary ---

export function AiSummaryPanel({ caseRef, state, agent }: { caseRef: string | null; state: DetailState; agent: Agent }) {
  const canRun = useCan("cases:review");
  const run = agent.detail;
  return (
    <Panel className="col-span-12 h-[340px] xl:col-span-5">
      <PanelHeader title="Source-Grounded AI Summary" icon={<Sparkles />} meta={caseRef ?? undefined}
        actions={caseRef && <Link href={`/investigations/${caseRef}`} className="flex items-center gap-1 text-[11px] text-accent hover:underline">Open case <ExternalLink className="size-3" /></Link>} />
      <PanelBody className="p-3">
        <CaseGate ref_={caseRef} state={state}>
          {(d) => {
            const rules = d.indicators.filter((i) => i.source === "rule");
            const ml = d.indicators.filter((i) => i.source === "ml");
            const top = [...rules].sort((a, b) => "hml".indexOf(a.severity[0]) - "hml".indexOf(b.severity[0])).slice(0, 4);
            if (run?.report) {
              const failed = run.report._validation?.failed?.finding ?? [];
              const ev = run.report._evidence ?? {};
              return (
                <div className="flex flex-col gap-2.5">
                  <div className="flex items-center gap-2 text-[10.5px] text-muted">
                    <RunStatus status={run.status} /><span>run #{run.id} · {run.model}</span>
                    {run.coverage && <Tag tone={(run.coverage.findings_supported.value ?? 0) >= 0.75 ? "ok" : "warn"} className="ml-auto">
                      {Math.round((run.coverage.findings_supported.value ?? 0) * 100)}% findings supported</Tag>}
                  </div>
                  <p className="leading-relaxed text-text">{run.report.summary}</p>
                  <div className="label-caps">Key findings ({run.report.findings.length}) · invalid citations: {run.coverage?.invalid_citations ?? 0}</div>
                  <ul className="flex flex-col gap-1.5">
                    {run.report.findings.slice(0, 5).map((f, i) => (
                      <li key={i} className={cn("flex items-start gap-1.5 border-l-2 pl-2", failed.includes(i) ? "border-risk" : "border-ok/60")}>
                        {failed.includes(i) ? <XCircle className="mt-0.5 size-3 shrink-0 text-risk" /> : <CheckCircle2 className="mt-0.5 size-3 shrink-0 text-ok" />}
                        <div className="min-w-0 flex-1">
                          <div className="text-text">{f.statement}</div>
                          <div className="mt-0.5 flex flex-wrap gap-1">{f.refs.map((r) => <RefChip key={r} refId={r.trim()} ev={ev[r.trim()]} caseRef={d.case.case_ref} invalid />)}</div>
                        </div>
                      </li>
                    ))}
                  </ul>
                  <Link href={`/investigations/${d.case.case_ref}`} className="text-[11px] text-accent hover:underline">Full report, citation checks and execution trace →</Link>
                </div>
              );
            }
            return (
              <div className="flex flex-col gap-3">
                <div className="flex items-start gap-2 border border-line bg-panel-2/50 p-2.5">
                  <Bot className="mt-0.5 size-4 shrink-0 text-faint" />
                  <div className="text-[11.5px]">
                    <div className="font-medium text-text">{agent.active ? "AI investigation in progress…" : run?.status === "failed" ? "The last AI investigation failed." : "No AI investigation has been run for this case."}</div>
                    <div className="text-muted">{run?.status === "failed" ? run.error : "The AI summary, its validated citations and evidence-coverage indicators appear after a run. Below are the deterministic findings it is grounded in."}</div>
                  </div>
                  {canRun && (
                    <button onClick={agent.start} disabled={agent.starting || agent.active}
                      className="ml-auto flex h-7 shrink-0 items-center gap-1 border border-accent/50 px-2 text-[11.5px] text-accent hover:bg-accent/10 disabled:opacity-50">
                      {agent.active || agent.starting ? <Loader2 className="size-3 animate-spin" /> : <Play className="size-3" />}Run
                    </button>
                  )}
                </div>
                <div>
                  <div className="label-caps mb-1.5">Key findings · rules ({rules.length}) · ML ({ml.length})</div>
                  <ul className="flex flex-col gap-1.5">
                    {top.map((i) => (
                      <li key={i.id} className="flex items-start gap-2 border-l-2 border-line-strong pl-2">
                        <SourceBadge source={i.source} />
                        <div className="min-w-0 flex-1">
                          <div className="text-text">{i.detail}</div>
                          <div className="text-[10.5px] text-muted">
                            {i.rule_id} · {i.title}
                            {i.transaction_id && <> · source: <Link className="font-mono text-accent hover:underline" href={`/investigations/${d.case.case_ref}#txn-${i.transaction_id}`}>txn {i.transaction_id}</Link></>}
                          </div>
                        </div>
                        <SeverityBadge severity={i.severity} />
                      </li>
                    ))}
                    {ml.slice(0, 2).map((i) => (
                      <li key={i.id} className="flex items-start gap-2 border-l-2 border-info/50 pl-2">
                        <SourceBadge source="ml" />
                        <div className="min-w-0 flex-1">
                          <div className="text-text">{i.detail}</div>
                          <div className="text-[10.5px] text-muted">Statistical rarity, not a determination · source: <Link className="font-mono text-accent hover:underline" href={`/investigations/${d.case.case_ref}#txn-${i.transaction_id}`}>txn {i.transaction_id}</Link></div>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            );
          }}
        </CaseGate>
      </PanelBody>
    </Panel>
  );
}

// ------------------------------------------------------ E. Approval lane ---

const DECISIONS = [
  { action: "approve", label: "Approve", icon: CheckCircle2, cls: "border-ok/50 text-ok hover:bg-ok/10" },
  { action: "request_information", label: "Request More Information", icon: HelpCircle, cls: "border-warn/50 text-warn hover:bg-warn/10" },
  { action: "escalate", label: "Escalate", icon: ShieldAlert, cls: "border-risk/50 text-risk hover:bg-risk/10" },
];

export function ApprovalLanePanel({ caseRef, state, agent, onChanged }: { caseRef: string | null; state: DetailState; agent: Agent; onChanged: () => void }) {
  const rec = agent.detail?.report?.reviewer_recommendation;
  const [action, setAction] = useState<string | null>(null);
  return (
    <Panel className="col-span-12 h-[290px] md:col-span-6 xl:col-span-4">
      <PanelHeader title="Human Approval Lane" icon={<UserCheck />} />
      <PanelBody className="p-3">
        <CaseGate ref_={caseRef} state={state}>
          {(d) => {
            const prep = d.available_actions.filter((a) => a === "start_investigation" || a === "submit_for_review" || a === "assign_to_me");
            return (
              <div className="flex flex-col gap-2.5">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-accent">{d.case.case_ref}</span>
                  <StatusBadge status={d.case.status} /><RiskBadge risk={d.case.risk_category} />
                </div>
                <div className="grid grid-cols-[110px_1fr] gap-y-1 text-[11.5px]">
                  <span className="text-muted">Suggested action</span>
                  {rec ? (
                    <span className="flex flex-wrap items-center gap-1">
                      <Tag tone={ACTION_TONE[rec.suggested_action] ?? "muted"}>{ACTION_LABEL[rec.suggested_action] ?? rec.suggested_action}</Tag>
                      {rec.suggested_outcome && <Tag>{humanize(rec.suggested_outcome)}</Tag>}
                      {(agent.detail?.guardrails.length ?? 0) > 0 && <Tag tone="warn" className="gap-1"><ShieldAlert className="size-3" />guardrail</Tag>}
                    </span>
                  ) : <span className="text-faint">None. No AI investigation run.</span>}
                  <span className="text-muted">AI rationale</span>
                  {rec ? <span className="line-clamp-3 text-text" title={rec.rationale}>{rec.rationale}</span> : <span className="text-faint">Not available</span>}
                  <span className="text-muted">Risk indicators</span>
                  <span className="flex flex-wrap gap-1">
                    {[...new Set(d.indicators.map((i) => i.rule_id ?? "ML"))].map((r) => <Tag key={r} className="font-mono">{r}</Tag>)}
                  </span>
                </div>
                <div className="mt-1 grid grid-cols-1 gap-1.5">
                  {DECISIONS.map(({ action: a, label, icon: Icon, cls }) => {
                    const allowed = d.available_actions.includes(a);
                    return (
                      <button key={a} disabled={!allowed} onClick={() => setAction(a)}
                        title={allowed ? undefined : "Not available in the current status or for your role"}
                        className={cn("flex h-7 items-center gap-2 border px-2.5 text-[12px] font-medium disabled:cursor-not-allowed disabled:border-line disabled:text-faint disabled:hover:bg-transparent", cls)}>
                        <Icon className="size-3.5" /> {label}
                      </button>
                    );
                  })}
                </div>
                {prep.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 border-t border-line pt-2 text-[11px] text-muted">
                    Workflow:
                    {prep.map((a) => (
                      <button key={a} onClick={() => setAction(a)} className="flex items-center gap-1 border border-line px-2 py-0.5 text-text hover:border-line-strong">
                        <Send className="size-3" />{ACTION_LABEL[a]}
                      </button>
                    ))}
                  </div>
                )}
                <ActionDialog caseRef={d.case.case_ref} action={action} outcomes={d.outcomes} open={action !== null}
                  onOpenChange={(o) => !o && setAction(null)} onDone={onChanged} />
              </div>
            );
          }}
        </CaseGate>
      </PanelBody>
    </Panel>
  );
}

// ------------------------------------------------- G. Reviewer confidence ---

function Meter({ label, value, detail, na }: { label: string; value?: number; detail: string; na?: string }) {
  const tone = value === undefined ? "" : value >= 0.75 ? "bg-ok" : value >= 0.4 ? "bg-warn" : "bg-risk";
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between">
        <span className="text-[11.5px] text-text">{label}</span>
        <span className="num text-[11.5px] text-text-strong">{value === undefined ? "N/A" : `${Math.round(value * 100)}%`}</span>
      </div>
      <div className="h-1 bg-panel-3">{value !== undefined && <div className={cn("h-full", tone)} style={{ width: `${value * 100}%` }} />}</div>
      <div className="text-[10.5px] text-muted">{na ?? detail}</div>
    </div>
  );
}

export function ReviewerConfidencePanel({ caseRef, state, agent }: { caseRef: string | null; state: DetailState; agent: Agent }) {
  const cov = agent.detail?.coverage;
  return (
    <Panel className="col-span-12 h-[290px] md:col-span-6 xl:col-span-3">
      <PanelHeader title="Reviewer Confidence" icon={<Gauge />} />
      <PanelBody className="p-3">
        <CaseGate ref_={caseRef} state={state}>
          {(d) => {
            const required = 3;
            const completeness = (required - Math.min(required, d.customer.missing_fields.length)) / required;
            const txnIds = new Set(d.indicators.filter((i) => i.transaction_id).map((i) => i.transaction_id));
            const both = [...txnIds].filter((t) =>
              d.indicators.some((i) => i.transaction_id === t && i.source === "rule") &&
              d.indicators.some((i) => i.transaction_id === t && i.source === "ml")).length;
            return (
              <div className="flex flex-col gap-3">
                <Meter label="Source completeness" value={completeness}
                  detail={d.customer.missing_fields.length ? `Missing KYC: ${d.customer.missing_fields.join(", ")}` : "All required KYC fields present"} />
                <Meter label="Signal agreement" value={txnIds.size ? both / txnIds.size : undefined}
                  detail={`${both} of ${txnIds.size} flagged transactions raised by both rules and ML`}
                  na={txnIds.size ? undefined : "No transaction-level indicators"} />
                <Meter label="Policy support" value={cov?.policy_support.value ?? undefined} detail={cov?.policy_support.detail ?? ""}
                  na={cov ? undefined : "Requires an AI investigation run"} />
                <Meter label="Evidence coverage" value={cov?.findings_supported.value ?? undefined} detail={cov?.findings_supported.detail ?? ""}
                  na={cov ? undefined : "Requires an AI investigation run"} />
                <p className="border-t border-line pt-2 text-[10.5px] text-faint">These describe evidence quality. They are not a probability that any conclusion is correct.</p>
              </div>
            );
          }}
        </CaseGate>
      </PanelBody>
    </Panel>
  );
}
