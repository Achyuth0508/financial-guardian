"use client";
import { Download, FileCheck2, History, Loader2, ScrollText, ShieldCheck, ShieldX } from "lucide-react";
import Link from "next/link";
import { Fragment, useState } from "react";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { apiGet, useApi } from "@/lib/client-api";
import { fmtDateTime } from "@/lib/format";
import type { AuditEvent } from "@/lib/types";

type Verify = { ok: boolean; events_checked: number; head_hash: string; first_invalid_event_id: number | null; reason: string | null; limitations: string };

export default function ReportingAuditPage() {
  const canAudit = useCan("audit:read");
  const [before, setBefore] = useState<number[]>([]);
  const cursor = before.at(-1);
  const events = useApi<{ items: AuditEvent[]; next_before_id: number | null }>(canAudit ? `audit/events?limit=50${cursor ? `&before_id=${cursor}` : ""}` : null);
  const [verify, setVerify] = useState<Verify | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [open, setOpen] = useState<number | null>(null);

  async function runVerify() {
    setVerifying(true);
    setVerifyError(null);
    try { setVerify(await apiGet<Verify>("audit/verify")); } catch (e) { setVerifyError(String(e instanceof Error ? e.message : e)); }
    setVerifying(false);
  }

  if (!canAudit) {
    return <div className="p-2"><Panel><Empty icon={<ScrollText />} title="Audit access required" detail="Viewing the audit log requires the audit:read permission (Auditor, Senior Reviewer or Administrator)." /></Panel></div>;
  }

  return (
    <div className="grid grid-cols-12 gap-2 p-2">
      <Panel className="col-span-12 lg:col-span-4">
        <PanelHeader title="Audit chain integrity" icon={<ShieldCheck />} />
        <div className="flex flex-col gap-3 p-3 text-[11.5px]">
          <p className="text-muted">Recomputes the SHA-256 hash of every audit event and checks each link to the previous event.</p>
          <button onClick={runVerify} disabled={verifying} className="flex h-8 items-center justify-center gap-2 bg-info font-medium text-white hover:bg-info/90 disabled:opacity-60">
            {verifying && <Loader2 className="size-3.5 animate-spin" />} Verify audit chain
          </button>
          {verifyError && <ErrorState message={verifyError} />}
          {verify && (
            <div className={`border p-2.5 ${verify.ok ? "border-ok/40 bg-ok/5" : "border-risk/50 bg-risk/5"}`}>
              <div className={`flex items-center gap-2 font-semibold ${verify.ok ? "text-ok" : "text-risk"}`}>
                {verify.ok ? <ShieldCheck className="size-4" /> : <ShieldX className="size-4" />}
                {verify.ok ? "Chain intact" : `Integrity failure at event #${verify.first_invalid_event_id}`}
              </div>
              <div className="mt-1 text-muted">{verify.events_checked.toLocaleString()} events verified</div>
              {verify.reason && <div className="mt-1 text-risk">{verify.reason}</div>}
              <div className="mt-1 break-all font-mono text-[10px] text-faint">head {verify.head_hash}</div>
            </div>
          )}
          <div className="border-t border-line pt-2 text-[10.5px] text-faint">
            <b className="text-muted">Limitations.</b> {verify?.limitations ?? "Detects modification, deletion, insertion or reordering within the chain. Does not detect removal of the newest events or a full rewrite by a database owner."}
          </div>
        </div>
        <PanelHeader title="Investigation reports" icon={<FileCheck2 />} className="border-t" />
        <ReportExport />
      </Panel>

      <Panel className="col-span-12 h-[calc(100vh-70px)] lg:col-span-8">
        <PanelHeader title="Audit events" icon={<ScrollText />} meta="append-only · newest first" />
        <PanelBody>
          {events.loading && !events.data && <Loading />}
          {events.error && <ErrorState message={events.error} onRetry={events.reload} className="m-3" />}
          {events.data && (
            <table className="table-dense w-full">
              <thead><tr><th>#</th><th>Time</th><th>Event</th><th>Entity</th><th>Actor</th><th>Hash</th></tr></thead>
              <tbody>
                {events.data.items.map((e) => (
                  <Fragment key={e.id}>
                    <tr className="cursor-pointer" onClick={() => setOpen(open === e.id ? null : e.id)}>
                      <td className="num text-muted">{e.id}</td>
                      <td className="text-muted">{fmtDateTime(e.ts)}</td>
                      <td><Tag tone={e.event_type.startsWith("review.") ? "info" : e.event_type.includes("fail") ? "risk" : "muted"} className="font-mono">{e.event_type}</Tag></td>
                      <td className="font-mono text-[11px]">{e.entity_type}:{e.entity_id}</td>
                      <td className="text-muted">{e.actor_id ?? "system"}</td>
                      <td className="font-mono text-[10.5px] text-faint">{e.hash.slice(0, 16)}…</td>
                    </tr>
                    {open === e.id && (
                      <tr className="!bg-panel-2/60"><td /><td colSpan={5} className="!h-auto whitespace-pre-wrap py-2 font-mono text-[10.5px] text-muted">
                        {JSON.stringify(e.payload, null, 2)}{"\n"}prev_hash {e.prev_hash}{"\n"}hash      {e.hash}
                      </td></tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          )}
        </PanelBody>
        <div className="flex h-8 items-center justify-end gap-1 border-t border-line px-3 text-[11px]">
          <button disabled={before.length === 0} onClick={() => setBefore(before.slice(0, -1))} className="border border-line px-2 py-0.5 text-muted hover:text-text disabled:opacity-40">Newer</button>
          <button disabled={!events.data?.next_before_id} onClick={() => setBefore([...before, events.data!.next_before_id!])} className="border border-line px-2 py-0.5 text-muted hover:text-text disabled:opacity-40">Older</button>
        </div>
      </Panel>
      <ExecutionHistory />
    </div>
  );
}

function ReportExport() {
  const [ref, setRef] = useState("");
  const valid = /^FG-\d{4}-\d{5}$/.test(ref.trim());
  const href = (f: string) => `/api/proxy/investigations/${encodeURIComponent(ref.trim())}/report?format=${f}`;
  return (
    <div className="flex flex-col gap-2 p-3 text-[11.5px]">
      <p className="text-muted">Built only from stored records: case, indicators, the latest AI run with its citation checks, human actions and the case audit trail. Each export is audited and carries a content SHA-256.</p>
      <input value={ref} onChange={(e) => setRef(e.target.value.toUpperCase())} placeholder="Case ID, e.g. FG-2026-00003"
        aria-label="Case ID" className="h-8 border border-line bg-panel-2 px-2 font-mono text-[12px] outline-none focus:border-accent" />
      <div className="flex gap-2">
        {["pdf", "json"].map((f) => (
          <a key={f} href={valid ? href(f) : undefined} aria-disabled={!valid} download
            className={`flex h-7 flex-1 items-center justify-center gap-1.5 border border-line uppercase ${valid ? "text-text hover:border-accent" : "pointer-events-none opacity-40"}`}>
            <Download className="size-3" />{f}
          </a>
        ))}
      </div>
    </div>
  );
}

type ToolExec = { id: number; run_id: number; case_ref: string; tool: string; requested_by: string; status: string; duration_ms: number | null; evidence_refs: number; error: string | null; created_at: string };
type LlmCallRow = { id: number; purpose: string; model: string; agent_run_id: number | null; input_tokens: number | null; output_tokens: number | null; latency_ms: number; status: string; error: string | null; created_at: string };
type RunRow = { id: number; case_ref: string; status: string; model: string | null; tool_call_count: number; invalid_citations: number | null; suggested_action: string | null; guardrails: number; created_at: string };
type ActionRow = { id: number; case_ref: string; action: string; reviewer: { full_name: string }; previous_status: string; new_status: string; reason: string; created_at: string };

const TABS = [["runs", "AI runs"], ["tools", "Tool executions"], ["llm", "Model calls"], ["actions", "Reviewer activity"]] as const;

function ExecutionHistory() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("runs");
  const path = { runs: "reporting/agent-runs", tools: "reporting/tool-executions", llm: "reporting/llm-calls", actions: "reviewer-actions" }[tab];
  const data = useApi<unknown[]>(`${path}?limit=100`);
  const st = (s: string) => <Tag tone={s === "ok" || s === "awaiting_review" || s === "reviewed" ? "ok" : s === "rejected" || s === "error" || s === "failed" ? "risk" : "muted"}>{s}</Tag>;
  return (
    <Panel className="col-span-12 h-[480px]">
      <PanelHeader title="Execution history" icon={<History />} meta="from agent_runs, agent_steps, llm_calls, reviewer_actions"
        actions={<div className="flex gap-1">{TABS.map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`h-6 px-2 text-[11px] ${tab === k ? "bg-accent/15 text-accent" : "text-muted hover:text-text"}`}>{l}</button>))}</div>} />
      <PanelBody>
        {data.loading && !data.data && <Loading />}
        {data.error && <ErrorState message={data.error} onRetry={data.reload} className="m-3" />}
        {data.data?.length === 0 && <Empty title="No records yet" />}
        {!!data.data?.length && (
          <table className="table-dense w-full">
            {tab === "runs" && <><thead><tr><th>Run</th><th>Case</th><th>Status</th><th>Model</th><th>Tools</th><th>Invalid citations</th><th>Suggested</th><th>Guardrails</th><th>Created</th></tr></thead>
              <tbody>{(data.data as RunRow[]).map((r) => <tr key={r.id}><td className="num">#{r.id}</td><td><Link className="font-mono text-accent hover:underline" href={`/investigations/${r.case_ref}`}>{r.case_ref}</Link></td><td>{st(r.status)}</td><td className="text-muted">{r.model ?? "—"}</td><td className="num">{r.tool_call_count}</td><td className={`num ${r.invalid_citations ? "text-risk" : ""}`}>{r.invalid_citations ?? "—"}</td><td>{r.suggested_action ?? "—"}</td><td className="num">{r.guardrails}</td><td className="text-muted">{fmtDateTime(r.created_at)}</td></tr>)}</tbody></>}
            {tab === "tools" && <><thead><tr><th>Step</th><th>Run</th><th>Case</th><th>Tool</th><th>Requested by</th><th>Status</th><th>Evidence refs</th><th>Duration</th><th>Time</th></tr></thead>
              <tbody>{(data.data as ToolExec[]).map((r) => <tr key={r.id}><td className="num text-muted">{r.id}</td><td className="num">#{r.run_id}</td><td className="font-mono">{r.case_ref}</td><td className="font-mono text-[11px]">{r.tool}</td><td>{r.requested_by}</td><td title={r.error ?? ""}>{st(r.status)}</td><td className="num">{r.evidence_refs}</td><td className="num text-muted">{r.duration_ms ?? "—"} ms</td><td className="text-muted">{fmtDateTime(r.created_at)}</td></tr>)}</tbody></>}
            {tab === "llm" && <><thead><tr><th>#</th><th>Purpose</th><th>Model</th><th>Run</th><th>Tokens in/out</th><th>Latency</th><th>Status</th><th>Time</th></tr></thead>
              <tbody>{(data.data as LlmCallRow[]).map((r) => <tr key={r.id}><td className="num text-muted">{r.id}</td><td>{r.purpose}</td><td className="text-muted">{r.model}</td><td className="num">{r.agent_run_id ? `#${r.agent_run_id}` : "—"}</td><td className="num">{r.input_tokens ?? "—"} / {r.output_tokens ?? "—"}</td><td className="num">{(r.latency_ms / 1000).toFixed(1)} s</td><td title={r.error ?? ""}>{st(r.status)}</td><td className="text-muted">{fmtDateTime(r.created_at)}</td></tr>)}</tbody></>}
            {tab === "actions" && <><thead><tr><th>Case</th><th>Reviewer</th><th>Action</th><th>Status change</th><th>Reason</th><th>Time</th></tr></thead>
              <tbody>{(data.data as ActionRow[]).map((r) => <tr key={r.id}><td><Link className="font-mono text-accent hover:underline" href={`/investigations/${r.case_ref}`}>{r.case_ref}</Link></td><td>{r.reviewer.full_name}</td><td>{r.action}</td><td className="text-muted">{r.previous_status} → {r.new_status}</td><td className="max-w-[360px] truncate" title={r.reason}>{r.reason}</td><td className="text-muted">{fmtDateTime(r.created_at)}</td></tr>)}</tbody></>}
          </table>
        )}
      </PanelBody>
    </Panel>
  );
}
