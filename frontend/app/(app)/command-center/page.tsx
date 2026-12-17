"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";
import { AiSummaryPanel, ApprovalLanePanel, ReviewerConfidencePanel } from "@/components/command-center/case-panels";
import { QueuePanel } from "@/components/command-center/queue-panel";
import {
  EscalationPanel, EvidencePacketPanel, PilotMetricsPanel, PolicyAssistantPanel,
} from "@/components/command-center/system-panels";
import { useAgentRuns } from "@/components/agent/use-agent";
import { DemoBadge } from "@/components/fg/badges";
import { Stat } from "@/components/fg/panel";
import { useApi } from "@/lib/client-api";
import type { CaseDetail, CaseListItem, Page, PilotMetrics } from "@/lib/types";

function CommandCenter() {
  const router = useRouter();
  const params = useSearchParams();
  const selected = params.get("case");
  const metrics = useApi<PilotMetrics>("metrics/pilot");
  const top = useApi<Page<CaseListItem>>(selected ? null : "investigations?open_only=true&page_size=1");
  const detail = useApi<CaseDetail>(selected ? `investigations/${selected}` : null);
  const agent = useAgentRuns(selected);

  // Default selection: the highest-priority open case.
  useEffect(() => {
    if (!selected && top.data?.items[0]) router.replace(`/command-center?case=${top.data.items[0].case_ref}`, { scroll: false });
  }, [selected, top.data, router]);

  const m = metrics.data;
  const s = m?.cases_by_status;
  const openCases = s ? s.new + s.under_investigation + s.awaiting_human_review + s.more_information_required + s.escalated : null;
  const refreshAll = () => { detail.reload(); metrics.reload(); };

  return (
    <div className="flex flex-col gap-2 p-2">
      <div className="flex items-center gap-1 border border-line bg-panel py-1.5">
        <div className="flex items-center gap-2 px-3">
          <h1 className="text-[13px] font-semibold tracking-wide text-text-strong">Command Center</h1>
          <DemoBadge />
        </div>
        <div className="grid flex-1 grid-cols-3 gap-1 md:grid-cols-6">
          <Stat label="Open cases" value={openCases ?? "—"} sub={m ? `${m.cases_total} total` : undefined} />
          <Stat label="New" value={s?.new ?? "—"} tone="info" sub="awaiting triage" />
          <Stat label="Awaiting review" value={s?.awaiting_human_review ?? "—"} tone="warn" sub="human decision needed" />
          <Stat label="More info" value={s?.more_information_required ?? "—"} tone="warn" />
          <Stat label="Escalated" value={s?.escalated ?? "—"} tone="risk" sub="senior review" />
          <Stat label="Transactions" value={m ? m.transactions_total.toLocaleString() : "—"} sub="ingested (synthetic)" />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-2">
        <QueuePanel selected={selected} onSelect={(ref) => router.replace(`/command-center?case=${ref}`, { scroll: false })} />
        <AiSummaryPanel caseRef={selected} state={detail} agent={agent} />
        <EvidencePacketPanel caseRef={selected} />
        <PolicyAssistantPanel />
        <ApprovalLanePanel caseRef={selected} state={detail} agent={agent} onChanged={refreshAll} />
        <EscalationPanel />
        <ReviewerConfidencePanel caseRef={selected} state={detail} agent={agent} />
        <PilotMetricsPanel data={metrics.data} error={metrics.error} reload={metrics.reload} />
      </div>
    </div>
  );
}

export default function CommandCenterPage() {
  return <Suspense><CommandCenter /></Suspense>;
}
