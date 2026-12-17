"use client";
import { FileText } from "lucide-react";
import { fmtDateTime } from "@/lib/format";
import type { DocumentItem } from "@/lib/types";
import { cn } from "@/lib/utils";
import { DOC_TYPE_LABEL, DocStatusBadge, InjectionBadge, VerificationBadge } from "./doc-badges";

export function DocumentTable({ items, selected, onSelect, compact = false }: {
  items: DocumentItem[]; selected?: string | null; onSelect: (d: DocumentItem) => void; compact?: boolean;
}) {
  return (
    <table className="table-dense w-full">
      <thead className="sticky top-0 z-10">
        <tr>
          <th>Document</th>
          <th>Type</th>
          {!compact && <th>Linked to</th>}
          <th>Uploaded</th>
          <th>Processing</th>
          <th>Verification</th>
        </tr>
      </thead>
      <tbody>
        {items.map((d) => (
          <tr key={d.doc_uuid} onClick={() => onSelect(d)}
            className={cn("cursor-pointer", selected === d.doc_uuid && "bg-accent/10 hover:bg-accent/10")}>
            <td className="max-w-[320px]">
              <div className="flex items-center gap-1.5">
                <FileText className="size-3.5 shrink-0 text-muted" />
                <span className="truncate text-text">{d.title}</span>
                <InjectionBadge doc={d} />
              </div>
            </td>
            <td className="text-muted">{DOC_TYPE_LABEL[d.document_type] ?? d.document_type}</td>
            {!compact && (
              <td className="font-mono text-[11px] text-muted">
                {d.access_scope === "global" ? "All reviewers" : d.case_ref ?? d.customer_ref ?? "-"}
              </td>
            )}
            <td className="text-muted">{fmtDateTime(d.uploaded_at)}</td>
            <td><DocStatusBadge status={d.status} /></td>
            <td>{d.access_scope === "global" ? <span className="text-faint">n/a</span> : <VerificationBadge status={d.verification_status} />}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
