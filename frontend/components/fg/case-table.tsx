"use client";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { PriorityBar, RiskBadge, StatusBadge } from "@/components/fg/badges";
import { fmtCountdown, fmtDateTime, fmtRelative } from "@/lib/format";
import type { CaseListItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export type CaseSort = "priority_desc" | "priority_asc" | "created_desc" | "created_asc";

function SortHeader({ label, field, sort, onSort }: {
  label: string; field: "priority" | "created"; sort: CaseSort; onSort: (s: CaseSort) => void;
}) {
  const active = sort.startsWith(field);
  const desc = sort.endsWith("desc");
  const Icon = !active ? ChevronsUpDown : desc ? ArrowDown : ArrowUp;
  return (
    <button className={cn("inline-flex items-center gap-1 uppercase", active && "text-text")}
      onClick={() => onSort(`${field}_${active && desc ? "asc" : "desc"}` as CaseSort)}>
      {label}<Icon className="size-3" />
    </button>
  );
}

export function CaseTable({ items, sort, onSort, selected, onRowClick, compact = false }: {
  items: CaseListItem[]; sort: CaseSort; onSort: (s: CaseSort) => void; selected?: string | null;
  onRowClick: (c: CaseListItem) => void; compact?: boolean;
}) {
  return (
    <table className="table-dense w-full">
      <thead className="sticky top-0 z-10">
        <tr>
          <th>Case ID</th>
          <th>Customer</th>
          {!compact && <th>Review type</th>}
          <th><SortHeader label="Priority" field="priority" sort={sort} onSort={onSort} /></th>
          <th>Risk</th>
          <th className="text-right">Indicators</th>
          <th><SortHeader label="Created" field="created" sort={sort} onSort={onSort} /></th>
          <th>Status</th>
          {!compact && <th>Assignee</th>}
        </tr>
      </thead>
      <tbody>
        {items.map((c) => {
          const sla = c.sla_due_at ? fmtCountdown(c.sla_due_at) : null;
          return (
            <tr key={c.case_ref} onClick={() => onRowClick(c)} tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && onRowClick(c)}
              className={cn("cursor-pointer", selected === c.case_ref && "!bg-info/10 shadow-[inset_2px_0_0_0_var(--color-accent)]")}>
              <td className="font-mono text-[11.5px] text-accent">{c.case_ref}</td>
              <td>
                <div className="font-mono text-[11.5px] text-text">{c.customer.external_ref}</div>
                <div className="max-w-[160px] truncate text-[10.5px] text-muted">{c.customer.full_name}</div>
              </td>
              {!compact && <td className="text-muted">{c.review_type}</td>}
              <td><PriorityBar score={c.priority_score} risk={c.risk_category} /></td>
              <td><RiskBadge risk={c.risk_category} /></td>
              <td className="num text-right text-muted">{c.indicator_count}</td>
              <td className="text-muted" title={fmtDateTime(c.created_at)}>{fmtRelative(c.created_at)}</td>
              <td>
                <div className="flex items-center gap-1.5">
                  <StatusBadge status={c.status} />
                  {sla && <span className={cn("num text-[10.5px]", sla.overdue ? "text-risk" : "text-warn")} title="Escalation SLA (configured deadline)">{sla.text}</span>}
                </div>
              </td>
              {!compact && <td className="text-muted">{c.assignee?.full_name ?? <span className="text-faint">Unassigned</span>}</td>}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function Pagination({ page, pageSize, total, onPage }: {
  page: number; pageSize: number; total: number; onPage: (p: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex h-8 shrink-0 items-center justify-between border-t border-line px-3 text-[11px] text-muted">
      <span className="num">{total === 0 ? "0 results" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total}`}</span>
      <div className="flex items-center gap-1">
        <button disabled={page <= 1} onClick={() => onPage(page - 1)} className="border border-line px-2 py-0.5 hover:text-text disabled:opacity-40">Prev</button>
        <span className="num px-2">{page} / {pages}</span>
        <button disabled={page >= pages} onClick={() => onPage(page + 1)} className="border border-line px-2 py-0.5 hover:text-text disabled:opacity-40">Next</button>
      </div>
    </div>
  );
}
