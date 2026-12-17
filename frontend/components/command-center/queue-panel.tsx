"use client";
import { ExternalLink, ListChecks } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { CaseTable, type CaseSort } from "@/components/fg/case-table";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useApi } from "@/lib/client-api";
import type { CaseListItem, Page } from "@/lib/types";

const RISKS = ["all", "high", "elevated", "moderate"] as const;
const STATUSES = [
  ["open", "All open"], ["new", "New"], ["under_investigation", "Investigating"],
  ["awaiting_human_review", "Awaiting review"], ["more_information_required", "More info"], ["escalated", "Escalated"],
] as const;

export function QueuePanel({ selected, onSelect }: { selected: string | null; onSelect: (ref: string) => void }) {
  const [risk, setRisk] = useState<(typeof RISKS)[number]>("all");
  const [status, setStatus] = useState("open");
  const [sort, setSort] = useState<CaseSort>("priority_desc");
  const qs = new URLSearchParams({ sort, page_size: "15" });
  if (risk !== "all") qs.append("risk_category", risk);
  if (status === "open") qs.set("open_only", "true"); else qs.append("status", status);
  const { data, error, loading, reload } = useApi<Page<CaseListItem>>(`investigations?${qs}`);

  return (
    <Panel className="col-span-12 h-[340px] xl:col-span-7">
      <PanelHeader title="Prioritized Review Queue" icon={<ListChecks />} meta={data ? `${data.total} cases` : undefined}
        actions={<>
          <select aria-label="Status filter" value={status} onChange={(e) => setStatus(e.target.value)}
            className="h-6 border border-line bg-panel-2 px-1.5 text-[11px] text-text">
            {STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <div className="flex border border-line">
            {RISKS.map((r) => (
              <button key={r} onClick={() => setRisk(r)}
                className={`h-6 px-2 text-[10.5px] uppercase tracking-wide ${risk === r ? "bg-info/15 text-text" : "text-muted hover:text-text"}`}>
                {r}
              </button>
            ))}
          </div>
          <Link href="/review-queue" className="ml-1 flex items-center gap-1 text-[11px] text-accent hover:underline">
            Full queue <ExternalLink className="size-3" />
          </Link>
        </>} />
      <PanelBody>
        {loading && !data && <Loading />}
        {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
        {data && data.items.length === 0 && <Empty title="No cases match these filters" />}
        {data && data.items.length > 0 && (
          <CaseTable items={data.items} sort={sort} onSort={setSort} selected={selected} compact
            onRowClick={(c) => onSelect(c.case_ref)} />
        )}
      </PanelBody>
    </Panel>
  );
}
