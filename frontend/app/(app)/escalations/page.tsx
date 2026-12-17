"use client";
import { ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { RiskBadge, Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useApi } from "@/lib/client-api";
import { fmtCountdown, fmtDateTime } from "@/lib/format";
import type { Escalation } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function EscalationsPage() {
  const [status, setStatus] = useState<"open" | "resolved" | "all">("open");
  const { data, error, loading, reload } = useApi<Escalation[]>(`escalations?status=${status}`);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="p-2">
      <Panel className="h-[calc(100vh-70px)]">
        <PanelHeader title="Escalations" icon={<ShieldAlert />} meta={data ? `${data.length} ${status === "all" ? "total" : status}` : undefined}
          actions={<div className="flex border border-line">
            {(["open", "resolved", "all"] as const).map((s) => (
              <button key={s} onClick={() => setStatus(s)} className={cn("h-6 px-2.5 text-[11px] capitalize", status === s ? "bg-info/15 text-text" : "text-muted hover:text-text")}>{s}</button>
            ))}
          </div>} />
        <PanelBody>
          {loading && !data && <Loading />}
          {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
          {data?.length === 0 && <Empty title={`No ${status === "all" ? "" : status} escalations`} />}
          {data && data.length > 0 && (
            <table className="table-dense w-full">
              <thead><tr><th>Case</th><th>Customer</th><th>Risk</th><th>Reason</th><th>Raised by</th><th>Raised</th><th>SLA deadline</th><th>Time left</th><th>Status</th><th>Resolution</th></tr></thead>
              <tbody>
                {data.map((e) => {
                  const sla = fmtCountdown(e.due_at, now);
                  return (
                    <tr key={e.id}>
                      <td><Link href={`/investigations/${e.case_ref}`} className="font-mono text-accent hover:underline">{e.case_ref}</Link></td>
                      <td className="font-mono text-[11.5px]">{e.customer_ref}</td>
                      <td><RiskBadge risk={e.risk_category} /></td>
                      <td className="max-w-[320px] truncate" title={e.reason}>{e.reason}</td>
                      <td className="text-muted">{e.raised_by.full_name}</td>
                      <td className="text-muted">{fmtDateTime(e.created_at)}</td>
                      <td className="text-muted">{fmtDateTime(e.due_at)}</td>
                      <td className={cn("num font-semibold", e.status !== "open" ? "text-faint" : sla.overdue ? "text-risk" : sla.hoursLeft < 12 ? "text-warn" : "text-text")}>
                        {e.status === "open" ? (sla.overdue ? `Overdue ${sla.text.slice(1)}` : sla.text) : "—"}
                      </td>
                      <td><Tag tone={e.status === "open" ? "warn" : "ok"}>{e.status}</Tag></td>
                      <td className="max-w-[240px] truncate text-muted" title={e.resolution ?? ""}>{e.resolution ?? "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </PanelBody>
        <div className="border-t border-line px-3 py-1.5 text-[10.5px] text-faint">SLA deadlines are set when a case is escalated, from the configured ESCALATION_SLA_HOURS value.</div>
      </Panel>
    </div>
  );
}
