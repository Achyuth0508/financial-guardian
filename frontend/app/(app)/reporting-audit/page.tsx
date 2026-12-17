"use client";
import { FileCheck2, Loader2, ScrollText, ShieldCheck, ShieldX } from "lucide-react";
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
        <div className="p-3 text-[11.5px] text-muted">Exportable investigation reports are not built yet.</div>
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
    </div>
  );
}
