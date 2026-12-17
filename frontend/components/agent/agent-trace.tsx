"use client";
import { Bot, ChevronRight, Cpu, GitBranch, ShieldAlert, Wrench } from "lucide-react";
import { useState } from "react";
import { Tag } from "@/components/fg/badges";
import { humanize } from "@/lib/format";
import type { AgentRunDetail, AgentStep } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_ICON = { node: GitBranch, tool: Wrench, llm: Bot, guardrail: ShieldAlert };

function Json({ value }: { value: unknown }) {
  return <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all bg-bg/60 p-2 font-mono text-[10.5px] text-muted">{JSON.stringify(value, null, 2)}</pre>;
}

function StepRow({ s }: { s: AgentStep }) {
  const [open, setOpen] = useState(false);
  const Icon = KIND_ICON[s.kind] ?? GitBranch;
  const tone = s.status === "ok" ? "ok" : s.status === "rejected" ? "warn" : "risk";
  const title = s.tool_name ?? (s.kind === "llm" ? "model turn" : s.kind === "guardrail" ? "policy guardrail" : humanize(s.node));
  const llmTools = s.kind === "llm" ? (s.result?.requested_tools as string[] | undefined) : undefined;
  return (
    <li className="border-b border-line/60">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-2 py-1.5 text-left hover:bg-panel-3/50">
        <ChevronRight className={cn("size-3 shrink-0 text-faint transition-transform", open && "rotate-90")} />
        <span className="w-5 text-right font-mono text-[10.5px] text-faint">{s.seq}</span>
        <span className="w-28 shrink-0 truncate font-mono text-[10.5px] text-muted">{s.node}</span>
        <Icon className={cn("size-3.5 shrink-0", s.kind === "llm" ? "text-accent" : s.kind === "guardrail" ? "text-warn" : "text-muted")} />
        <span className="min-w-0 flex-1 truncate text-text">
          {title}
          {s.requested_by && <span className="ml-1.5 text-[10.5px] text-faint">by {s.requested_by}</span>}
          {llmTools && llmTools.length > 0 && <span className="ml-1.5 text-[10.5px] text-muted">→ {llmTools.join(", ")}</span>}
          {s.kind === "llm" && llmTools?.length === 0 && <span className="ml-1.5 text-[10.5px] text-muted">→ finished gathering</span>}
        </span>
        {s.evidence_refs.length > 0 && <span className="text-[10.5px] text-muted">{s.evidence_refs.length} refs</span>}
        <span className="num w-14 text-right text-[10.5px] text-faint">{s.duration_ms ? `${s.duration_ms} ms` : ""}</span>
        <Tag tone={tone}>{s.status}</Tag>
      </button>
      {open && (
        <div className="grid gap-2 px-8 pb-2 lg:grid-cols-2">
          {s.error && <div className="border-l-2 border-risk bg-risk/5 p-1.5 text-[11px] text-risk lg:col-span-2">{s.error}</div>}
          {s.args && <div><div className="label-caps mb-1">Arguments (validated)</div><Json value={s.args} /></div>}
          {s.result && <div className={cn(!s.args && "lg:col-span-2")}><div className="label-caps mb-1">Result</div><Json value={s.result} /></div>}
          {s.evidence_refs.length > 0 && (
            <div className="lg:col-span-2"><div className="label-caps mb-1">Evidence registered</div>
              <div className="flex flex-wrap gap-1 font-mono text-[10px] text-muted">{s.evidence_refs.map((r) => <span key={r} className="border border-line px-1">{r}</span>)}</div>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

/** Full execution trace: nodes, tool calls (who requested them, validated args, results), model turns, guardrails. */
export function AgentTrace({ run }: { run: AgentRunDetail }) {
  const tools = run.steps.filter((s) => s.kind === "tool");
  const invalid = run.citation_checks.filter((c) => !c.valid);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-3 text-[11px] text-muted">
        <span>{run.steps.length} steps</span>
        <span>{tools.length} tool calls ({tools.filter((t) => t.requested_by === "llm").length} chosen by the model)</span>
        <span>{tools.filter((t) => t.status === "rejected").length} rejected</span>
        <span>{run.citation_checks.length} citation checks ({invalid.length} failed)</span>
        <span>{run.llm_calls.length} model calls</span>
      </div>
      <ul className="border border-line">{run.steps.map((s) => <StepRow key={s.seq} s={s} />)}</ul>

      {run.citation_checks.length > 0 && (
        <div>
          <div className="label-caps mb-1">Citation validation</div>
          <table className="table-dense w-full">
            <thead><tr><th>Section</th><th>#</th><th>Reference</th><th>Check</th><th>Detail</th></tr></thead>
            <tbody>
              {run.citation_checks.map((c, i) => (
                <tr key={i}>
                  <td>{c.section}</td><td className="num">{c.item_index + 1}</td>
                  <td className="font-mono text-[10.5px]">{c.ref}</td>
                  <td><Tag tone={c.valid ? "ok" : "risk"}>{humanize(c.reason)}</Tag></td>
                  <td className="max-w-[360px] truncate text-muted" title={c.detail ?? ""}>{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {run.llm_calls.length > 0 && (
        <div>
          <div className="label-caps mb-1 flex items-center gap-1"><Cpu className="size-3" />Model calls</div>
          <table className="table-dense w-full">
            <thead><tr><th>Model</th><th>Status</th><th>Tokens in / out</th><th>Latency</th><th>Error</th></tr></thead>
            <tbody>
              {run.llm_calls.map((c) => (
                <tr key={c.id}>
                  <td className="font-mono text-[10.5px]">{c.model}</td>
                  <td><Tag tone={c.status === "ok" ? "ok" : "risk"}>{c.status}</Tag></td>
                  <td className="num">{c.input_tokens ?? "-"} / {c.output_tokens ?? "-"}</td>
                  <td className="num">{(c.latency_ms / 1000).toFixed(1)} s</td>
                  <td className="max-w-[360px] truncate text-muted" title={c.error ?? ""}>{c.error}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
