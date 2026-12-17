"use client";
import { Activity, UserCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CaseTable, type CaseSort } from "@/components/fg/case-table";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader, Stat } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { useApi } from "@/lib/client-api";
import { ACTION_LABEL, STATUS_LABEL, fmtPct, fmtRelative } from "@/lib/format";
import type { CaseListItem, Page, PilotMetrics, ReviewAction } from "@/lib/types";

export default function HumanOversightPage() {
  const router = useRouter();
  const canSeeAll = useCan("cases:read_all");
  const [sort, setSort] = useState<CaseSort>("priority_desc");
  const pending = useApi<Page<CaseListItem>>(`investigations?status=awaiting_human_review&status=more_information_required&sort=${sort}&page_size=50`);
  const feed = useApi<ReviewAction[]>(canSeeAll ? "reviewer-actions?limit=60" : null);
  const metrics = useApi<PilotMetrics>("metrics/pilot");
  const d = metrics.data?.human_decisions ?? {};

  return (
    <div className="grid grid-cols-12 gap-2 p-2">
      <div className="col-span-12 grid grid-cols-2 gap-1 border border-line bg-panel py-1.5 md:grid-cols-5">
        <Stat label="Approvals" value={d.approve ?? 0} tone="ok" />
        <Stat label="Info requests" value={d.request_information ?? 0} tone="warn" />
        <Stat label="Escalations" value={d.escalate ?? 0} tone="risk" />
        <Stat label="Escalations resolved" value={d.resolve_escalation ?? 0} />
        <Stat label="Human approval rate" value={fmtPct(metrics.data?.human_approval_rate)} sub="approvals ÷ all decisions" />
      </div>

      <Panel className="col-span-12 h-[calc(100vh-150px)] min-h-[420px] xl:col-span-7">
        <PanelHeader title="Pending human decisions" icon={<UserCheck />} meta={pending.data ? `${pending.data.total} cases` : undefined}
          actions={<span className="text-[11px] text-muted">No case is closed or escalated without a recorded human action.</span>} />
        <PanelBody>
          {pending.loading && !pending.data && <Loading />}
          {pending.error && <ErrorState message={pending.error} onRetry={pending.reload} className="m-3" />}
          {pending.data?.items.length === 0 && <Empty title="Nothing awaiting a decision" />}
          {pending.data && pending.data.items.length > 0 &&
            <CaseTable items={pending.data.items} sort={sort} onSort={setSort} compact onRowClick={(c) => router.push(`/investigations/${c.case_ref}`)} />}
        </PanelBody>
      </Panel>

      <Panel className="col-span-12 h-[calc(100vh-150px)] min-h-[420px] xl:col-span-5">
        <PanelHeader title="Reviewer activity" icon={<Activity />} />
        <PanelBody>
          {!canSeeAll && <Empty title="Not available for your role" detail="The cross-case activity feed requires the cases:read_all permission." />}
          {feed.loading && !feed.data && <Loading />}
          {feed.error && <ErrorState message={feed.error} onRetry={feed.reload} className="m-3" />}
          {feed.data?.length === 0 && <Empty title="No reviewer actions yet" />}
          <ul>
            {feed.data?.map((a) => (
              <li key={a.id} className="border-b border-line/70 px-3 py-2">
                <div className="flex items-center gap-2 text-[11.5px]">
                  <span className="font-medium text-text">{a.reviewer.full_name}</span>
                  <span className="text-muted">{ACTION_LABEL[a.action]?.toLowerCase() ?? a.action}</span>
                  <Link href={`/investigations/${a.case_ref}`} className="font-mono text-accent hover:underline">{a.case_ref}</Link>
                  <span className="ml-auto text-[10.5px] text-faint">{fmtRelative(a.created_at)}</span>
                </div>
                <div className="mt-0.5 flex items-center gap-2 text-[11px] text-muted">
                  {a.previous_status !== a.new_status && <span>{STATUS_LABEL[a.previous_status]} → {STATUS_LABEL[a.new_status]}</span>}
                  {a.outcome && <Tag tone="ok">{a.outcome.replace(/_/g, " ")}</Tag>}
                </div>
                <div className="mt-0.5 truncate text-[11px] text-text/80" title={a.reason}>{a.reason}</div>
              </li>
            ))}
          </ul>
        </PanelBody>
      </Panel>
    </div>
  );
}
