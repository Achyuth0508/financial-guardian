"use client";
import { Radar, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Pagination } from "@/components/fg/case-table";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { TransactionsTable } from "@/components/investigation/transactions-table";
import { apiSend, useApi } from "@/lib/client-api";
import type { Page, Transaction } from "@/lib/types";

type Facets = { categories: string[]; channels: string[]; date_range: [string, string]; total: number; customers: number };
type Batch = { id: number; filename: string; row_count: number; accepted_count: number; rejected_count: number;
  errors: { row: number | null; external_id: string | null; error: string }[]; created_at: string };
const FIELD = "h-7 border border-line bg-panel-2 px-2 text-[12px] text-text placeholder:text-faint";

export function TransactionExplorer() {
  const facets = useApi<Facets>("transactions/facets");
  const [f, setF] = useState({ customer_ref: "", min_amount: "", max_amount: "", date_from: "", date_to: "", category: "", channel: "", flagged: "any", sort: "ts_desc" });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [applied]);
  const qs = new URLSearchParams({ page: String(page), page_size: "50" });
  Object.entries(applied).forEach(([k, v]) => v && qs.set(k, k.startsWith("date") ? new Date(v).toISOString() : v));
  const { data, error, loading, reload } = useApi<Page<Transaction>>(`transactions?${qs}`);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="grid grid-cols-12 gap-2">
      <Panel className="col-span-12 h-[calc(100vh-170px)] min-h-[480px] xl:col-span-9">
        <PanelHeader title="Transaction monitoring" icon={<Radar />} meta={data ? `${data.total.toLocaleString()} matching` : undefined}
          actions={<Tag tone="warn">Synthetic data</Tag>} />
        <form onSubmit={(e) => { e.preventDefault(); setApplied(f); }} className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2">
          <input aria-label="Customer" className={`${FIELD} w-32 font-mono`} placeholder="CUST-00001" value={f.customer_ref} onChange={set("customer_ref")} />
          <input aria-label="Min amount" className={`${FIELD} w-24`} type="number" min={0} placeholder="Min €" value={f.min_amount} onChange={set("min_amount")} />
          <input aria-label="Max amount" className={`${FIELD} w-24`} type="number" min={0} placeholder="Max €" value={f.max_amount} onChange={set("max_amount")} />
          <input aria-label="From" className={FIELD} type="date" value={f.date_from} onChange={set("date_from")} />
          <input aria-label="To" className={FIELD} type="date" value={f.date_to} onChange={set("date_to")} />
          <select aria-label="Category" className={FIELD} value={f.category} onChange={set("category")}>
            <option value="">All categories</option>{facets.data?.categories.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select aria-label="Channel" className={FIELD} value={f.channel} onChange={set("channel")}>
            <option value="">All channels</option>{facets.data?.channels.map((c) => <option key={c}>{c}</option>)}
          </select>
          <select aria-label="Flagged" className={FIELD} value={f.flagged} onChange={set("flagged")}>
            <option value="any">All transactions</option><option value="either">Flagged (rule or ML)</option>
            <option value="rule">Rule hits only</option><option value="ml">ML anomalies only</option>
          </select>
          <select aria-label="Sort" className={FIELD} value={f.sort} onChange={set("sort")}>
            <option value="ts_desc">Newest first</option><option value="ts_asc">Oldest first</option>
            <option value="amount_desc">Largest amount</option><option value="amount_asc">Smallest amount</option>
          </select>
          <button className="h-7 bg-info px-3 text-[12px] font-medium text-white hover:bg-info/90">Apply</button>
        </form>
        <PanelBody>
          {loading && !data && <Loading />}
          {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
          {data?.items.length === 0 && <Empty title="No transactions match" />}
          {data && data.items.length > 0 && <TransactionsTable txns={data.items} />}
        </PanelBody>
        {data && <Pagination page={data.page} pageSize={data.page_size} total={data.total} onPage={setPage} />}
      </Panel>
      <div className="col-span-12 flex flex-col gap-2 xl:col-span-3">
        <Panel>
          <PanelHeader title="Dataset" />
          <dl className="grid grid-cols-2 gap-y-1 p-3 text-[11.5px]">
            <dt className="text-muted">Transactions</dt><dd className="num text-right">{facets.data?.total.toLocaleString() ?? "—"}</dd>
            <dt className="text-muted">Customers</dt><dd className="num text-right">{facets.data?.customers ?? "—"}</dd>
            <dt className="text-muted">From</dt><dd className="text-right">{facets.data?.date_range[0]?.slice(0, 10) ?? "—"}</dd>
            <dt className="text-muted">To</dt><dd className="text-right">{facets.data?.date_range[1]?.slice(0, 10) ?? "—"}</dd>
          </dl>
        </Panel>
        <UploadPanel onUploaded={() => { facets.reload(); reload(); }} />
      </div>
    </div>
  );
}

function UploadPanel({ onUploaded }: { onUploaded: () => void }) {
  const canWrite = useCan("documents:write");
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Batch | null>(null);

  async function upload(file: File) {
    setBusy(true);
    const form = new FormData();
    form.append("file", file);
    try {
      const b = await apiSend<Batch>("POST", "transactions/upload", form);
      setResult(b);
      toast.success(`Ingested ${b.accepted_count} of ${b.row_count} rows`);
      onUploaded();
    } catch (e) {
      toast.error("Upload rejected", { description: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <Panel>
      <PanelHeader title="Ingest transactions (CSV)" icon={<Upload />} />
      <div className="flex flex-col gap-2 p-3 text-[11.5px]">
        <p className="text-muted">Columns: <code className="text-[10.5px] text-text">external_id, customer_ref, counterparty_ref, counterparty_name, amount, currency, timestamp, direction, channel, category</code>. Max 25 MB. Each row is validated; invalid rows are rejected with a reason.</p>
        <input ref={input} type="file" accept=".csv,text/csv" disabled={!canWrite || busy} aria-label="CSV file"
          onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
          className="text-[11px] file:mr-2 file:h-7 file:border file:border-line file:bg-panel-3 file:px-2 file:text-text disabled:opacity-50" />
        {!canWrite && <div className="text-warn">Your role cannot upload data.</div>}
        {busy && <Loading label="Validating and ingesting" className="p-2" />}
        {result && (
          <div className="border border-line bg-panel-2/50 p-2">
            <div className="flex gap-3"><span>Rows {result.row_count}</span><span className="text-ok">Accepted {result.accepted_count}</span><span className="text-risk">Rejected {result.rejected_count}</span></div>
            {result.errors.slice(0, 8).map((e, i) => <div key={i} className="mt-1 text-[10.5px] text-muted">{e.row ? `Row ${e.row}` : "File"}{e.external_id ? ` (${e.external_id})` : ""}: {e.error}</div>)}
            <div className="mt-1 text-[10.5px] text-faint">New transactions are scored when an administrator runs detection.</div>
          </div>
        )}
      </div>
    </Panel>
  );
}
