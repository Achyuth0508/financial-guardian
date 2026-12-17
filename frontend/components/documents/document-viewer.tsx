"use client";
import { ExternalLink, FileText, Loader2, ShieldAlert, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { apiSend, useApi } from "@/lib/client-api";
import { fmtDate, fmtDateTime, humanize } from "@/lib/format";
import type { DocumentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { DOC_TYPE_LABEL, DocStatusBadge, fmtBytes, VerificationBadge } from "./doc-badges";

function Meta({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col">
      <span className="label-caps">{k}</span>
      <span className="truncate text-text">{v}</span>
    </div>
  );
}

/** Metadata, extracted passages (what retrieval and citations point at), the original file, and lifecycle actions. */
export function DocumentViewer({ docUuid, focusChunkId, onChanged, className }: {
  docUuid: string; focusChunkId?: number | null; onChanged?: () => void; className?: string;
}) {
  const { data: d, error, loading, reload } = useApi<DocumentDetail>(`documents/${docUuid}`);
  const [view, setView] = useState<"passages" | "original">("passages");
  const [dialog, setDialog] = useState<null | "delete" | "verified" | "rejected">(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const canReview = useCan("cases:review");
  const focusRef = useRef<HTMLDivElement | null>(null);

  // Poll while the background ingestion job is still running.
  useEffect(() => {
    if (!d || (d.status !== "uploaded" && d.status !== "processing")) return;
    const t = setTimeout(() => void reload(), 1500);
    return () => clearTimeout(t);
  }, [d, reload]);

  useEffect(() => {
    focusRef.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [focusChunkId, d?.chunks.length]);

  async function act() {
    setBusy(true);
    try {
      if (dialog === "delete") {
        await apiSend("DELETE", `documents/${docUuid}`, { reason });
        toast.success("Document deleted", { description: "Vectors, extracted text and the file were removed; the deletion is in the audit log." });
      } else {
        await apiSend("POST", `documents/${docUuid}/verify`, { status: dialog, note: reason });
        toast.success(`Marked ${dialog}`);
      }
      setDialog(null);
      setReason("");
      await reload();
      onChanged?.();
    } catch (e) {
      toast.error("Action refused", { description: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel className={className}>
      <PanelHeader title="Document" icon={<FileText />} meta={d?.policy_code ?? d?.case_ref ?? undefined}
        actions={d && d.status !== "deleted" && (
          <a href={`/api/proxy/documents/${docUuid}/file`} target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[11px] text-accent hover:underline">
            Open file <ExternalLink className="size-3" />
          </a>
        )} />
      <PanelBody className="flex flex-col">
        {loading && !d && <Loading />}
        {error && <ErrorState message={error} onRetry={reload} className="m-3" />}
        {d && (
          <>
            <div className="border-b border-line p-3">
              <div className="mb-2 text-[13px] font-medium text-text-strong">{d.title}</div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-[11.5px] sm:grid-cols-4">
                <Meta k="Type" v={DOC_TYPE_LABEL[d.document_type] ?? d.document_type} />
                <Meta k="Visibility" v={d.access_scope === "global" ? "All reviewers" : d.access_scope === "customer" ? `Customer ${d.customer_ref}` : `Case ${d.case_ref}`} />
                <Meta k="Processing" v={<DocStatusBadge status={d.status} />} />
                <Meta k="Verification" v={d.access_scope === "global" ? "n/a" : <VerificationBadge status={d.verification_status} />} />
                <Meta k="Uploaded" v={`${fmtDateTime(d.uploaded_at)} · ${d.uploaded_by_name ?? d.source}`} />
                <Meta k="Size / pages" v={`${fmtBytes(d.size_bytes)} · ${d.page_count ?? "-"} p · ${d.chunk_count ?? "-"} passages`} />
                <Meta k="Retain until" v={d.retention_until ? fmtDate(d.retention_until) : "-"} />
                <Meta k="SHA-256" v={<span className="font-mono text-[10.5px]" title={d.sha256}>{d.sha256.slice(0, 16)}…</span>} />
              </div>
              {d.injection_flags.length > 0 && (
                <div className="mt-3 flex gap-2 border-l-2 border-risk bg-risk/5 p-2 text-[11.5px]">
                  <ShieldAlert className="mt-0.5 size-3.5 shrink-0 text-risk" />
                  <div>
                    <div className="font-medium text-risk">This document contains text that looks like instructions to an AI system or reviewer.</div>
                    <div className="text-muted">
                      Patterns: {d.injection_flags.map(humanize).join(", ")}. The text is handled as data only: it cannot change
                      a case, and the AI is told to treat it as untrusted. Report it per DOC-STD-004 §4.
                    </div>
                  </div>
                </div>
              )}
              {d.status === "failed" && <ErrorState className="mt-3" message={`Processing failed: ${d.error}`} />}
              {d.status === "deleted" && (
                <div className="mt-3 border-l-2 border-line-strong bg-panel-2 p-2 text-[11.5px] text-muted">
                  Deleted {d.deleted_at && fmtDateTime(d.deleted_at)}: {d.deletion_reason}
                </div>
              )}
              {d.status !== "deleted" && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  {d.access_scope !== "global" && canReview && (
                    <>
                      <Button size="sm" variant="outline" className="h-7 text-[11.5px]" onClick={() => setDialog("verified")}>Mark verified</Button>
                      <Button size="sm" variant="outline" className="h-7 text-[11.5px]" onClick={() => setDialog("rejected")}>Reject</Button>
                    </>
                  )}
                  <Button size="sm" variant="outline" className="h-7 gap-1 text-[11.5px] text-risk"
                    disabled={!!d.deletion_blocked_reason} title={d.deletion_blocked_reason ?? undefined}
                    onClick={() => setDialog("delete")}>
                    <Trash2 className="size-3" />Delete
                  </Button>
                  {d.deletion_blocked_reason && <span className="text-[11px] text-faint">{d.deletion_blocked_reason}</span>}
                </div>
              )}
            </div>

            <div className="flex h-8 shrink-0 items-center gap-3 border-b border-line px-3 text-[11.5px]">
              {(["passages", "original"] as const).map((v) => (
                <button key={v} onClick={() => setView(v)}
                  className={cn("h-full border-b-2 border-transparent capitalize text-muted", view === v && "border-accent text-text")}>
                  {v === "passages" ? `Extracted passages (${d.chunks.length})` : "Original file"}
                </button>
              ))}
            </div>

            {view === "passages" ? (
              <div className="flex-1 space-y-1.5 overflow-auto p-3">
                {(d.status === "uploaded" || d.status === "processing") && (
                  <div className="flex items-center gap-2 text-muted"><Loader2 className="size-3.5 animate-spin" />Extracting and indexing…</div>
                )}
                {d.chunks.map((c) => (
                  <div key={c.id} ref={c.id === focusChunkId ? focusRef : undefined}
                    className={cn("border border-line bg-panel-2/50 p-2",
                      c.id === focusChunkId && "border-accent bg-accent/10",
                      c.injection_suspected && "border-l-2 border-l-risk")}>
                    <div className="mb-1 flex items-center gap-2 text-[10.5px] text-muted">
                      <span className="font-mono">#{c.chunk_index + 1}</span>
                      {c.page_number && <span>page {c.page_number}</span>}
                      {c.section && <span className="truncate text-text">§ {c.section}</span>}
                      {c.injection_suspected && <Tag tone="risk">untrusted instructions</Tag>}
                    </div>
                    <div className="whitespace-pre-wrap text-[12px] leading-relaxed text-text">{c.text}</div>
                  </div>
                ))}
              </div>
            ) : d.status === "deleted" ? null : d.mime_type === "application/pdf" ? (
              <iframe title={d.title} src={`/api/proxy/documents/${docUuid}/file`} className="min-h-[520px] flex-1 bg-white" />
            ) : (
              <iframe title={d.title} sandbox="" src={`/api/proxy/documents/${docUuid}/file`} className="min-h-[520px] flex-1 bg-panel-2" />
            )}
          </>
        )}
      </PanelBody>

      <Dialog open={dialog !== null} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{dialog === "delete" ? "Delete document" : dialog === "verified" ? "Mark document verified" : "Reject document"}</DialogTitle>
            <DialogDescription>
              {dialog === "delete"
                ? "The file, its extracted text and its vectors are removed. A tombstone record and an audit event are kept."
                : "Records your assessment of the document's authenticity. This is written to the audit log under your name."}
            </DialogDescription>
          </DialogHeader>
          <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" rows={3} />
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialog(null)}>Cancel</Button>
            <Button variant={dialog === "delete" ? "destructive" : "default"} disabled={reason.trim().length < 5 || busy} onClick={act}>
              {busy && <Loader2 className="size-3.5 animate-spin" />}Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  );
}
