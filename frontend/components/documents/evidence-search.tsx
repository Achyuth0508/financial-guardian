"use client";
import { Loader2, Search, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { apiSend } from "@/lib/client-api";
import type { Passage } from "@/lib/types";

/** Why a passage was returned: semantic similarity, keyword coverage, or both. Relevance only, not answer confidence. */
export function MatchInfo({ p }: { p: Passage }) {
  return (
    <span className="ml-auto flex items-center gap-1.5 font-mono text-[10.5px]"
      title="Hybrid retrieval. Semantic = cosine similarity of embeddings; keyword = share of your query's words found in the passage. Neither is a probability that the passage is correct.">
      <span className={p.match === "keyword" ? "text-faint" : "text-ok"}>sim {p.score.toFixed(2)}</span>
      <span className={p.match === "semantic" ? "text-faint" : "text-ok"}>kw {Math.round(p.keyword_coverage * 100)}%</span>
    </span>
  );
}

/** Semantic (vector) search over evidence the current user is allowed to see. */
export function EvidenceSearch({ caseRef, onOpen }: { caseRef?: string; onOpen: (docUuid: string, chunkId: number) => void }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [hits, setHits] = useState<Passage[] | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (q.trim().length < 2) return;
    setBusy(true);
    setErr(null);
    try {
      setHits(await apiSend<Passage[]>("POST", "documents/search", { query: q.trim(), case_ref: caseRef, limit: 10 }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 p-2">
      <form onSubmit={run} className="flex gap-1">
        <div className="relative flex-1">
          <Search className="absolute left-2 top-2 size-3.5 text-faint" />
          <input value={q} onChange={(e) => setQ(e.target.value)} maxLength={500}
            placeholder={caseRef ? `Search this case's evidence by meaning…` : "Search evidence passages by meaning…"}
            className="h-8 w-full border border-line bg-panel-2 pl-7 pr-2 text-[12px] placeholder:text-faint focus:border-accent focus:outline-none" />
        </div>
        <button type="submit" disabled={busy} className="h-8 border border-line bg-accent/15 px-3 text-[12px] text-accent disabled:opacity-40">
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : "Search"}
        </button>
      </form>
      <div className="min-h-0 flex-1 space-y-1 overflow-auto">
        {err && <div className="border-l-2 border-risk bg-risk/5 p-2 text-risk">{err}</div>}
        {hits && hits.length === 0 && (
          <div className="p-2 text-[11.5px] text-muted">No passage passed the relevance threshold. Try different wording.</div>
        )}
        {hits?.map((h) => (
          <button key={h.chunk_id} onClick={() => onOpen(h.document_uuid, h.chunk_id)}
            className="block w-full border border-line bg-panel-2/40 p-1.5 text-left text-[11.5px] hover:border-accent">
            <div className="flex items-center gap-1.5 text-muted">
              <span className="truncate text-text">{h.title}</span>
              {h.case_ref && <span className="font-mono text-[10.5px]">{h.case_ref}</span>}
              {h.page_number && <span>p.{h.page_number}</span>}
              {h.injection_suspected && <ShieldAlert className="size-3 text-risk" />}
              <MatchInfo p={h} />
            </div>
            <div className="mt-0.5 line-clamp-2 text-text/90">{h.text}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
