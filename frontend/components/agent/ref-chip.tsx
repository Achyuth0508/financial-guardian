"use client";
import Link from "next/link";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { EvidenceIndexItem } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_TONE: Record<string, string> = {
  transaction: "border-info/50 text-info", indicator: "border-warn/50 text-warn", policy: "border-ok/50 text-ok",
  evidence: "border-accent/50 text-accent", metric: "border-line-strong text-text", customer: "border-line-strong text-text",
  watchlist: "border-risk/50 text-risk",
};

function hrefFor(caseRef: string, ev?: EvidenceIndexItem): string | null {
  const l = ev?.link;
  if (!l) return null;
  if (l.type === "chunk" && l.document_uuid) return `/evidence-center?doc=${l.document_uuid}&chunk=${l.chunk_id}`;
  if (l.type === "transaction" && l.id) return `/investigations/${caseRef}#txn-${l.id}`;
  return null;
}

/** A citation. Hover shows exactly what the reference contains; click opens the source where possible. */
export function RefChip({ refId, ev, caseRef, invalid }: { refId: string; ev?: EvidenceIndexItem; caseRef: string; invalid?: boolean }) {
  const href = hrefFor(caseRef, ev);
  const cls = cn("inline-flex h-[17px] items-center rounded-[2px] border px-1 font-mono text-[10px] leading-none",
    invalid || !ev ? "border-risk/60 bg-risk/10 text-risk line-through" : KIND_TONE[ev.kind] ?? "border-line text-muted",
    href && "hover:bg-panel-3");
  const chip = href ? <Link href={href} className={cls}>{refId}</Link> : <span className={cls}>{refId}</span>;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{chip}</TooltipTrigger>
      <TooltipContent className="max-w-sm border border-line bg-panel-2 p-2 text-[11px] text-text">
        {!ev ? <span className="text-risk">Not found in this run&apos;s evidence. The model cited something no tool returned.</span> : (
          <div className="space-y-1">
            <div className="font-medium">{ev.label}</div>
            {ev.text ? <div className="line-clamp-6 whitespace-pre-wrap text-muted">{ev.text}</div> : (
              <div className="grid grid-cols-[auto_1fr] gap-x-2 font-mono text-[10.5px] text-muted">
                {Object.entries(ev.data).filter(([, v]) => v !== null && typeof v !== "object").slice(0, 10).map(([k, v]) => (
                  <span key={k} className="contents"><span>{k}</span><span className="text-text">{String(v)}</span></span>
                ))}
              </div>
            )}
          </div>
        )}
      </TooltipContent>
    </Tooltip>
  );
}
