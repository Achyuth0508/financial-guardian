"use client";
import { AlertTriangle, CheckCircle2, CircleSlash, Gavel, HelpCircle, ListTodo, ShieldAlert, XCircle } from "lucide-react";
import { Tag } from "@/components/fg/badges";
import { ACTION_LABEL, humanize } from "@/lib/format";
import type { AgentCoverage, AgentRunDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { RefChip } from "./ref-chip";

export const ACTION_TONE: Record<string, "ok" | "warn" | "risk"> = { approve: "ok", request_information: "warn", escalate: "risk" };

export function CoverageMeters({ coverage, compact = false }: { coverage: AgentCoverage; compact?: boolean }) {
  const items: [string, keyof AgentCoverage][] = [
    ["Findings supported", "findings_supported"], ["Indicator coverage", "indicator_coverage"],
    ["Policy support", "policy_support"], ["Data consistency", "data_consistency"],
  ];
  return (
    <div className={cn("grid gap-2", compact ? "grid-cols-2" : "grid-cols-2 lg:grid-cols-4")}>
      {items.map(([label, key]) => {
        const c = coverage[key] as { value: number | null; detail: string };
        const v = c.value;
        const tone = v === null ? "" : v >= 0.75 ? "bg-ok" : v >= 0.4 ? "bg-warn" : "bg-risk";
        return (
          <div key={key} className="flex flex-col gap-1" title={c.detail}>
            <div className="flex items-baseline justify-between text-[11px]">
              <span className="text-muted">{label}</span>
              <span className="num text-text-strong">{v === null ? "N/A" : `${Math.round(v * 100)}%`}</span>
            </div>
            <div className="h-1 bg-panel-3">{v !== null && <div className={cn("h-full", tone)} style={{ width: `${v * 100}%` }} />}</div>
            {!compact && <span className="text-[10.5px] text-faint">{c.detail}</span>}
          </div>
        );
      })}
    </div>
  );
}

/** The validated report. Items that failed citation validation are marked, not hidden. */
export function AgentReportView({ run }: { run: AgentRunDetail }) {
  const rep = run.report;
  if (!rep) return null;
  const failed = rep._validation?.failed ?? {};
  const ev = rep._evidence ?? {};
  const chips = (refs: string[], invalid?: boolean) => (
    <span className="inline-flex flex-wrap gap-1">{refs.map((r) => <RefChip key={r} refId={r.trim()} ev={ev[r.trim()]} caseRef={run.case_ref} invalid={invalid && !ev[r.trim()]} />)}</span>
  );
  const rec = rep.reviewer_recommendation;
  return (
    <div className="flex flex-col gap-3">
      <div className="border-l-2 border-accent bg-panel-2/50 p-2.5">
        <div className="label-caps mb-1">AI summary · for human review</div>
        <p className="leading-relaxed text-text">{rep.summary}</p>
      </div>
      {run.coverage && <CoverageMeters coverage={run.coverage} />}
      {run.coverage && <p className="text-[10.5px] text-faint">{run.coverage.note}</p>}

      <section>
        <div className="label-caps mb-1.5">Findings ({rep.findings.length})</div>
        <ul className="flex flex-col gap-1.5">
          {rep.findings.map((f, i) => {
            const bad = failed.finding?.includes(i);
            const checks = run.citation_checks.filter((c) => c.section === "finding" && c.item_index === i && !c.valid);
            return (
              <li key={i} className={cn("border-l-2 pl-2", bad ? "border-risk" : "border-ok/60")}>
                <div className="flex items-start gap-1.5">
                  {bad ? <XCircle className="mt-0.5 size-3.5 shrink-0 text-risk" /> : <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-ok" />}
                  <div className="min-w-0 flex-1">
                    <div className={cn("text-text", bad && "text-text/70")}>{f.statement}</div>
                    {f.quote && <div className="text-[11px] italic text-muted">“{f.quote}”</div>}
                    <div className="mt-0.5 flex flex-wrap items-center gap-1.5">{chips(f.refs, true)}
                      {checks.map((c, k) => <Tag key={k} tone="risk">{humanize(c.reason)}{c.detail ? `: ${c.detail}` : ""}</Tag>)}
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {rep.risk_indicators.length > 0 && (
        <section>
          <div className="label-caps mb-1.5">Potential risk indicators</div>
          <ul className="flex flex-col gap-1">
            {rep.risk_indicators.map((r, i) => (
              <li key={i} className="flex flex-wrap items-center gap-1.5"><AlertTriangle className="size-3 text-warn" /><span>{r.indicator}</span>{chips(r.refs, true)}</li>
            ))}
          </ul>
        </section>
      )}

      {rep.policy_references.length > 0 && (
        <section>
          <div className="label-caps mb-1.5">Policy references</div>
          <ul className="flex flex-col gap-1">
            {rep.policy_references.map((p, i) => {
              const bad = failed.policy?.includes(i);
              return (
                <li key={i} className={cn("border-l-2 pl-2 text-[11.5px]", bad ? "border-risk" : "border-ok/60")}>
                  <div className="flex items-center gap-1.5">{chips([p.ref], true)}<span className="text-muted">{ev[p.ref]?.label}</span>
                    {bad ? <Tag tone="risk">quote not verified</Tag> : <Tag tone="ok">verbatim</Tag>}</div>
                  <div className="italic text-muted">“{p.quote}”</div>
                  <div className="text-text/90">{p.relevance}</div>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <div className="grid gap-3 md:grid-cols-2">
        <section>
          <div className="label-caps mb-1.5 flex items-center gap-1"><HelpCircle className="size-3" />Missing information</div>
          {rep.missing_information.length ? <ul className="list-disc pl-4 text-[11.5px] text-text">{rep.missing_information.map((m, i) => <li key={i}>{m}</li>)}</ul>
            : <span className="text-[11.5px] text-faint">None stated</span>}
        </section>
        <section>
          <div className="label-caps mb-1.5 flex items-center gap-1"><ListTodo className="size-3" />Suggested next steps</div>
          {rep.suggested_next_steps.length ? <ul className="list-disc pl-4 text-[11.5px] text-text">{rep.suggested_next_steps.map((m, i) => <li key={i}>{m}</li>)}</ul>
            : <span className="text-[11.5px] text-faint">None stated</span>}
        </section>
      </div>

      <section className="border border-line bg-panel-2/40 p-2.5">
        <div className="label-caps mb-1.5 flex items-center gap-1"><Gavel className="size-3" />Reviewer recommendation (suggestion only)</div>
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone={ACTION_TONE[rec.suggested_action] ?? "muted"}>{ACTION_LABEL[rec.suggested_action] ?? rec.suggested_action}</Tag>
          {rec.suggested_outcome && <Tag>{humanize(rec.suggested_outcome)}</Tag>}
          {chips(rec.refs, true)}
        </div>
        <p className="mt-1.5 text-[11.5px] leading-relaxed text-text">{rec.rationale}</p>
        {run.guardrails.map((g, i) => (
          <div key={i} className="mt-2 flex gap-1.5 border-l-2 border-warn bg-warn/5 p-1.5 text-[11px]">
            <ShieldAlert className="mt-0.5 size-3 shrink-0 text-warn" />
            <span><b className="text-warn">Policy guardrail {g.rule}:</b> changed the AI suggestion from <b>{ACTION_LABEL[g.from] ?? g.from}</b> to <b>{ACTION_LABEL[g.to] ?? g.to}</b>. {g.reason}</span>
          </div>
        ))}
        <div className="mt-2 flex items-center gap-1 text-[10.5px] text-faint"><CircleSlash className="size-3" />The AI cannot act on the case. A reviewer decides through the approval lane, with a recorded reason.</div>
      </section>
    </div>
  );
}
