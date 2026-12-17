import { ShieldAlert } from "lucide-react";
import { Dot, Tag } from "@/components/fg/badges";
import type { DocumentItem } from "@/lib/types";

const STATUS: Record<string, "ok" | "warn" | "risk" | "info" | "muted"> = {
  indexed: "ok", processing: "info", uploaded: "info", failed: "risk", deleted: "muted",
};

export function DocStatusBadge({ status }: { status: string }) {
  const tone = STATUS[status] ?? "muted";
  return <Tag tone={tone}><Dot tone={tone} />{status}</Tag>;
}

export function VerificationBadge({ status }: { status: string }) {
  const tone = status === "verified" ? "ok" : status === "rejected" ? "risk" : "muted";
  return <Tag tone={tone}>{status}</Tag>;
}

export const DOC_TYPE_LABEL: Record<string, string> = {
  policy: "Policy", procedure: "Procedure", transaction_report: "Transaction report",
  customer_verification: "Customer verification", investigation_evidence: "Investigation evidence",
};

export function InjectionBadge({ doc }: { doc: Pick<DocumentItem, "injection_flags"> }) {
  if (!doc.injection_flags.length) return null;
  return (
    <Tag tone="risk" className="gap-1" >
      <ShieldAlert className="size-3" /> instructions detected
    </Tag>
  );
}

export const fmtBytes = (n: number) =>
  n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`;
