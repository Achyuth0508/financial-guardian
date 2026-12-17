"use client";
import { ListChecks, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { CaseTable, Pagination, type CaseSort } from "@/components/fg/case-table";
import { DemoBadge } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useApi } from "@/lib/client-api";
import { STATUS_LABEL } from "@/lib/format";
import type { CaseListItem, Page } from "@/lib/types";

const SELECT = "h-7 border border-line bg-panel-2 px-2 text-[12px] text-text";

export default function ReviewQueuePage() {
  const router = useRouter();
  const [status, setStatus] = useState("open");
  const [risk, setRisk] = useState("");
  const [reviewType, setReviewType] = useState("");
  const [assigned, setAssigned] = useState("any");
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [sort, setSort] = useState<CaseSort>("priority_desc");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 300);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => setPage(1), [status, risk, reviewType, assigned, debouncedQ, sort]);

  const qs = new URLSearchParams({ sort, page: String(page), page_size: "25", assigned });
  if (status === "open") qs.set("open_only", "true"); else if (status !== "all") qs.append("status", status);
  if (risk) qs.append("risk_category", risk);
  if (reviewType) qs.set("review_type", reviewType);
  if (debouncedQ) qs.set("q", debouncedQ);
  const { data, error, loading, reload } = useApi<Page<CaseListItem>>(`investigations?${qs}`);

  return (
    <div className="flex h-full flex-col gap-2 p-2">
      <Panel className="min-h-0 flex-1">
        <PanelHeader title="Review Queue" icon={<ListChecks />} meta={data ? `${data.total} cases` : undefined} actions={<DemoBadge />} />
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2">
          <div className="relative">
            <Search className="absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-faint" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Case ID, customer, title…" aria-label="Search cases"
              className="h-7 w-64 border border-line bg-panel-2 pl-7 pr-2 text-[12px] placeholder:text-faint" />
          </div>
          <select aria-label="Status" className={SELECT} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="open">All open</option>
            <option value="all">All statuses</option>
            {Object.entries(STATUS_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select aria-label="Risk" className={SELECT} value={risk} onChange={(e) => setRisk(e.target.value)}>
            <option value="">All risk levels</option><option value="high">High</option>
            <option value="elevated">Elevated</option><option value="moderate">Moderate</option>
          </select>
          <select aria-label="Review type" className={SELECT} value={reviewType} onChange={(e) => setReviewType(e.target.value)}>
            <option value="">All review types</option><option>Transaction Monitoring</option>
            <option>Watchlist Review</option><option>KYC Refresh</option>
          </select>
          <select aria-label="Assignment" className={SELECT} value={assigned} onChange={(e) => setAssigned(e.target.value)}>
            <option value="any">Any assignee</option><option value="me">Assigned to me</option><option value="unassigned">Unassigned</option>
          </select>
        </div>
        <PanelBody>
          {loading && !data && <Loading />}
          {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
          {data?.items.length === 0 && <Empty title="No cases match these filters" detail="Adjust the filters or search term." />}
          {data && data.items.length > 0 && (
            <CaseTable items={data.items} sort={sort} onSort={setSort} onRowClick={(c) => router.push(`/investigations/${c.case_ref}`)} />
          )}
        </PanelBody>
        {data && <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
      </Panel>
    </div>
  );
}
