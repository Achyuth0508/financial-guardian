"use client";
/** Panels that are not tied to the selected case. */
import { Activity, FileStack, MessageSquareText, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DocumentTable } from "@/components/documents/doc-table";
import { PolicyAssistant } from "@/components/documents/policy-assistant";
import { RiskBadge, Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useApi } from "@/lib/client-api";
import { fmtCountdown, fmtDateTime, fmtDuration, fmtPct } from "@/lib/format";
import type { DocumentItem, Escalation, PilotMetrics } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Re-render every 30s so SLA countdowns stay current. */
function useNow(ms = 30_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

// ------------------------------------------------- C. Evidence packet ---

export function EvidencePacketPanel({ caseRef }: { caseRef: string | null }) {
  const router = useRouter();
  const { data, error, loading, reload } = useApi<DocumentItem[]>(caseRef ? `investigations/${caseRef}/evidence` : null);
  return (
    <Panel className="col-span-12 h-[290px] md:col-span-6 xl:col-span-4">
      <PanelHeader title="Compliance Evidence Packet" icon={<FileStack />} meta={caseRef ?? undefined}
        actions={caseRef && <Link href={`/investigations/${caseRef}#evidence`} className="text-[11px] text-accent hover:underline">Open</Link>} />
      <PanelBody>
        {!caseRef && <Empty title="No case selected" detail="Select a case in the review queue." />}
        {loading && !data && <Loading />}
        {error && <ErrorState message={error} onRetry={reload} className="m-2" />}
        {data && data.length === 0 && (
          <Empty title="No documents linked" detail={<>Upload evidence for <span className="font-mono">{caseRef}</span> from the case page or the Evidence Center.</>} />
        )}
        {data && data.length > 0 && (
          <DocumentTable compact items={data} onSelect={(d) => router.push(`/evidence-center?doc=${d.doc_uuid}`)} />
        )}
      </PanelBody>
    </Panel>
  );
}

// ------------------------------------------------- D. Policy assistant ---

export function PolicyAssistantPanel() {
  const router = useRouter();
  return (
    <Panel className="col-span-12 h-[290px] md:col-span-6 xl:col-span-4">
      <PanelHeader title="Internal Policy Assistant" icon={<MessageSquareText />}
        actions={<Link href="/policies" className="text-[11px] text-accent hover:underline">Policies</Link>} />
      <PanelBody className="flex flex-col p-2">
        <PolicyAssistant compact onOpenSource={(u, c) => router.push(`/evidence-center?doc=${u}&chunk=${c}`)} />
      </PanelBody>
    </Panel>
  );
}

// ------------------------------------------------- F. Escalation status ---

export function EscalationPanel() {
  const now = useNow();
  const { data, error, loading, reload } = useApi<Escalation[]>("escalations?status=open");
  return (
    <Panel className="col-span-12 h-[270px] md:col-span-6 xl:col-span-4">
      <PanelHeader title="Escalation Status" icon={<ShieldAlert />} meta={data ? `${data.length} open` : undefined}
        actions={<Link href="/escalations" className="text-[11px] text-accent hover:underline">All escalations</Link>} />
      <PanelBody>
        {loading && !data && <Loading />}
        {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
        {data?.length === 0 && <Empty title="No open escalations" />}
        <ul>
          {data?.map((e) => {
            const sla = fmtCountdown(e.due_at, now);
            const total = new Date(e.due_at).getTime() - new Date(e.created_at).getTime();
            const used = Math.min(1, Math.max(0, (now - new Date(e.created_at).getTime()) / total));
            return (
              <li key={e.id} className="border-b border-line/70 px-3 py-2">
                <div className="flex items-center gap-2">
                  <Link href={`/investigations/${e.case_ref}`} className="font-mono text-accent hover:underline">{e.case_ref}</Link>
                  <RiskBadge risk={e.risk_category} />
                  <span className={cn("num ml-auto text-[11.5px] font-semibold", sla.overdue ? "text-risk" : sla.hoursLeft < 12 ? "text-warn" : "text-text")}
                    title={`SLA deadline ${fmtDateTime(e.due_at)} (from configured ESCALATION_SLA_HOURS)`}>
                    {sla.overdue ? "OVERDUE " : "SLA "}{sla.text}
                  </span>
                </div>
                <div className="mt-0.5 truncate text-[11px] text-muted" title={e.reason}>{e.reason}</div>
                <div className="mt-1 flex items-center gap-2 text-[10.5px] text-faint">
                  <span>Raised by {e.raised_by.full_name}</span>·
                  <span>Assigned: {e.assignee?.full_name ?? "senior review pool"}</span>
                  <div className="ml-auto h-1 w-20 bg-panel-3"><div className={cn("h-full", sla.overdue ? "bg-risk" : "bg-warn")} style={{ width: `${used * 100}%` }} /></div>
                </div>
              </li>
            );
          })}
        </ul>
      </PanelBody>
    </Panel>
  );
}

// ----------------------------------------------------- H. Pilot metrics ---

export function PilotMetricsPanel({ data, error, reload }: { data: PilotMetrics | null; error: string | null; reload: () => void }) {
  const ev = data?.model_evaluation;
  const rows = ev ? ([["isolation_forest", "Isolation Forest"], ["rules_engine", "Rules engine"], ["intersection", "Both agree"]] as const) : [];
  return (
    <Panel className="col-span-12 h-[270px] md:col-span-6 xl:col-span-5">
      <PanelHeader title="Pilot Metrics" icon={<Activity />} actions={<Tag tone="warn">Synthetic workspace</Tag>} />
      <PanelBody className="p-3">
        {error && <ErrorState message={error} onRetry={reload} />}
        {!data && !error && <Loading />}
        {data && (
          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5 text-[11.5px]">
              <div className="label-caps">Workflow (measured)</div>
              {[
                ["Cases reviewed", data.cases_reviewed],
                ["Cases escalated", data.cases_escalated],
                ["Avg. review duration", fmtDuration(data.avg_review_duration_hours)],
                ["Human approval rate", fmtPct(data.human_approval_rate)],
                ["False-positive rate", "N/A"],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between border-b border-line/60 pb-1">
                  <span className="text-muted">{k}</span><span className="num text-text-strong">{v}</span>
                </div>
              ))}
              <div className="text-[10px] text-faint">{data.false_positive_rate_note}</div>
            </div>
            <div className="flex flex-col gap-1.5">
              <div className="label-caps">Model evaluation {ev && <span className="normal-case tracking-normal text-faint">· {ev.version}</span>}</div>
              {!ev && <div className="text-[11px] text-muted">No trained model.</div>}
              {ev && (
                <table className="w-full text-[11px]">
                  <thead><tr className="text-left text-muted"><th className="font-normal">Method</th><th className="text-right font-normal">P</th><th className="text-right font-normal">R</th><th className="text-right font-normal">F1</th></tr></thead>
                  <tbody>
                    {rows.map(([k, label]) => (
                      <tr key={k} className="border-t border-line/60">
                        <td className="py-1 text-text">{label}</td>
                        <td className="num text-right">{ev.methods[k].precision.toFixed(2)}</td>
                        <td className="num text-right">{ev.methods[k].recall.toFixed(2)}</td>
                        <td className="num text-right font-semibold text-text-strong">{ev.methods[k].f1.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {ev && <div className="text-[10px] leading-snug text-faint">Held-out window of {ev.split.test_rows.toLocaleString()} txns; labels are synthetic injected patterns, not real-world ground truth.</div>}
            </div>
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}
