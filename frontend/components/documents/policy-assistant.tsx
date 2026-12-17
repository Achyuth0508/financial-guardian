"use client";
import { BadgeCheck, CircleSlash, Loader2, Send, ShieldAlert, XCircle } from "lucide-react";
import { useState } from "react";
import { Tag } from "@/components/fg/badges";
import { MatchInfo } from "@/components/documents/evidence-search";
import { apiSend } from "@/lib/client-api";
import type { PolicyAnswer } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_COPY: Record<PolicyAnswer["answer_status"], { label: string; tone: "ok" | "warn" | "info" }> = {
  answered: { label: "Answered from policy text", tone: "ok" },
  insufficient_evidence: { label: "Insufficient evidence", tone: "warn" },
  passages_only: { label: "Passages only (no AI answer)", tone: "info" },
};

export const EXAMPLE_QUESTIONS = [
  "What is the policy for transactions exceeding a customer's normal baseline?",
  "How quickly must an escalated case be reviewed?",
  "What should I do when customer due diligence information is missing?",
];

/** Ask a question; the answer is grounded in retrieved policy passages and every citation is verified server-side. */
export function PolicyAssistant({ compact = false, onOpenSource }: {
  compact?: boolean; onOpenSource?: (docUuid: string, chunkId: number) => void;
}) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<PolicyAnswer | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function ask(question: string) {
    if (question.trim().length < 5) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await apiSend<PolicyAnswer>("POST", "policies/ask", { question: question.trim() }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const docFor = (chunkId: number | null) => res?.passages.find((p) => p.chunk_id === chunkId);
  const SourceLink = ({ chunkId, children }: { chunkId: number | null; children: React.ReactNode }) => {
    const p = docFor(chunkId);
    if (!p || !onOpenSource) return <>{children}</>;
    return <button onClick={() => onOpenSource(p.document_uuid, p.chunk_id)} className="text-left hover:underline">{children}</button>;
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className={cn("min-h-0 flex-1 overflow-auto", compact && "text-[11.5px]")}>
        {!res && !busy && !err && (
          <div className="space-y-1.5 text-muted">
            <div className="text-[11.5px]">Answers come only from the indexed policy library, with verified quotes. Try:</div>
            {EXAMPLE_QUESTIONS.slice(0, compact ? 2 : 3).map((e) => (
              <button key={e} onClick={() => { setQ(e); void ask(e); }}
                className="block w-full border border-line bg-panel-2/50 px-2 py-1 text-left text-[11.5px] text-text hover:border-accent">
                {e}
              </button>
            ))}
          </div>
        )}
        {busy && <div className="flex items-center gap-2 p-2 text-muted"><Loader2 className="size-3.5 animate-spin" />Retrieving policy passages…</div>}
        {err && <div className="border-l-2 border-risk bg-risk/5 p-2 text-risk">{err}</div>}
        {res && !busy && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <Tag tone={STATUS_COPY[res.answer_status].tone}>{STATUS_COPY[res.answer_status].label}</Tag>
              {res.model && <span className="text-[10.5px] text-faint">{res.model}</span>}
              {res.citations.length > 0 && <span className="text-[10.5px] text-muted">{res.citations.length} verified citation{res.citations.length > 1 ? "s" : ""}</span>}
              {res.rejected_citations.length > 0 && <Tag tone="risk">{res.rejected_citations.length} rejected</Tag>}
            </div>
            <div className="whitespace-pre-wrap leading-relaxed text-text">{res.answer}</div>
            {res.citations.length > 0 && (
              <div className="space-y-1">
                {res.citations.map((c, i) => (
                  <div key={i} className="flex gap-1.5 border-l-2 border-ok/60 bg-panel-2/50 px-2 py-1 text-[11px]">
                    <BadgeCheck className="mt-0.5 size-3 shrink-0 text-ok" />
                    <div className="min-w-0">
                      <SourceLink chunkId={c.chunk_id}>
                        <span className="font-medium text-text">{c.title}</span>
                        <span className="text-muted"> · p.{c.page_number}{c.section ? ` · § ${c.section}` : ""}</span>
                      </SourceLink>
                      <div className="italic text-muted">“{c.quote}”</div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {res.rejected_citations.length > 0 && !compact && (
              <div className="space-y-1">
                {res.rejected_citations.map((c, i) => (
                  <div key={i} className="flex gap-1.5 border-l-2 border-risk/60 bg-risk/5 px-2 py-1 text-[11px] text-muted">
                    <XCircle className="mt-0.5 size-3 shrink-0 text-risk" />
                    <span>{c.source_id}: {c.reason.replace(/_/g, " ")}: “{c.quote}”</span>
                  </div>
                ))}
              </div>
            )}
            {(res.answer_status !== "answered" || !compact) && res.passages.length > 0 && (
              <details open={res.answer_status === "passages_only"} className="text-[11px]">
                <summary className="cursor-pointer text-muted">Retrieved passages ({res.passages.length})</summary>
                <div className="mt-1 space-y-1">
                  {res.passages.map((p) => (
                    <div key={p.chunk_id} className="border border-line bg-panel-2/40 p-1.5">
                      <div className="flex items-center gap-1.5 text-muted">
                        <span className="font-mono">{p.source_id}</span>
                        <SourceLink chunkId={p.chunk_id}><span className="text-text">{p.title}</span></SourceLink>
                        <span>p.{p.page_number}{p.section ? ` · § ${p.section}` : ""}</span>
                        <MatchInfo p={p} />
                        {p.injection_suspected && <ShieldAlert className="size-3 text-risk" />}
                      </div>
                      <div className="mt-0.5 line-clamp-3 text-text/90">{p.text}</div>
                    </div>
                  ))}
                </div>
              </details>
            )}
            {res.mode === "no_match" && (
              <div className="flex items-center gap-1.5 text-[11px] text-muted"><CircleSlash className="size-3" />No passage passed the relevance threshold, so the AI was not asked.</div>
            )}
          </div>
        )}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); void ask(q); }} className="flex shrink-0 gap-1">
        <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={600}
          placeholder="Ask about monitoring, due diligence, escalation, documentation…"
          className="h-8 min-w-0 flex-1 border border-line bg-panel-2 px-2 text-[12px] placeholder:text-faint focus:border-accent focus:outline-none" />
        <button type="submit" disabled={busy || q.trim().length < 5} aria-label="Ask"
          className="grid size-8 place-items-center border border-line bg-accent/15 text-accent disabled:opacity-40">
          <Send className="size-3.5" />
        </button>
      </form>
    </div>
  );
}
