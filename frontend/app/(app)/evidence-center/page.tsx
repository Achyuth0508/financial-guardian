"use client";
import { FileSearch, FileStack, Search } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { DemoBadge } from "@/components/fg/badges";
import { Pagination } from "@/components/fg/case-table";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { DOC_TYPE_LABEL } from "@/components/documents/doc-badges";
import { DocumentTable } from "@/components/documents/doc-table";
import { DocumentViewer } from "@/components/documents/document-viewer";
import { EvidenceSearch } from "@/components/documents/evidence-search";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { useApi } from "@/lib/client-api";
import type { DocumentItem, Page } from "@/lib/types";

const SELECT = "h-7 border border-line bg-panel-2 px-2 text-[12px] text-text";

function EvidenceCenter() {
  const router = useRouter();
  const params = useSearchParams();
  const selected = params.get("doc");
  const focusChunk = params.get("chunk");
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [showDeleted, setShowDeleted] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 300);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => setPage(1), [debouncedQ, type, status, showDeleted]);

  const qs = new URLSearchParams({ page: String(page), page_size: "20" });
  if (debouncedQ) qs.set("q", debouncedQ);
  if (type) qs.set("document_type", type);
  if (status) qs.set("status", status);
  if (showDeleted) qs.set("include_deleted", "true");
  const { data, error, loading, reload } = useApi<Page<DocumentItem>>(`documents?${qs}`);

  const open = (uuid: string, chunk?: number) =>
    router.replace(`/evidence-center?doc=${uuid}${chunk ? `&chunk=${chunk}` : ""}`, { scroll: false });

  return (
    <div className="grid h-full grid-cols-12 gap-2 p-2">
      <div className="col-span-12 flex min-h-0 flex-col gap-2 xl:col-span-7">
        <Panel className="min-h-[360px] flex-[3]">
          <PanelHeader title="Evidence & Document Library" icon={<FileStack />} meta={data ? `${data.total} documents` : undefined}
            actions={<><DemoBadge /><UploadDialog onUploaded={(d) => { void reload(); open(d.doc_uuid); }} /></>} />
          <div className="flex flex-wrap items-center gap-1.5 border-b border-line p-2">
            <div className="relative">
              <Search className="absolute left-2 top-1.5 size-3.5 text-faint" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by title or file name"
                className="h-7 w-56 border border-line bg-panel-2 pl-7 pr-2 text-[12px] placeholder:text-faint focus:border-accent focus:outline-none" />
            </div>
            <select className={SELECT} value={type} onChange={(e) => setType(e.target.value)} aria-label="Document type">
              <option value="">All types</option>
              {Object.entries(DOC_TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className={SELECT} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Processing status">
              <option value="">Any status</option>
              {["indexed", "processing", "uploaded", "failed"].map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <label className="flex items-center gap-1 text-[11.5px] text-muted">
              <input type="checkbox" checked={showDeleted} onChange={(e) => setShowDeleted(e.target.checked)} />Show deleted
            </label>
          </div>
          <PanelBody>
            {loading && !data && <Loading />}
            {error && <ErrorState message={error} onRetry={reload} className="m-2" />}
            {data && data.items.length === 0 && <Empty title="No documents match" detail="Adjust the filters or upload a document." />}
            {data && data.items.length > 0 && (
              <DocumentTable items={data.items} selected={selected} onSelect={(d) => open(d.doc_uuid)} />
            )}
          </PanelBody>
          {data && <Pagination page={page} pageSize={20} total={data.total} onPage={setPage} />}
        </Panel>
        <Panel className="min-h-[260px] flex-[2]">
          <PanelHeader title="Semantic Evidence Search" icon={<Search />} meta="Qdrant · access-filtered" />
          <EvidenceSearch onOpen={(u, c) => open(u, c)} />
        </Panel>
      </div>
      <div className="col-span-12 min-h-0 xl:col-span-5">
        {selected ? (
          <DocumentViewer key={selected} docUuid={selected} focusChunkId={focusChunk ? Number(focusChunk) : null}
            onChanged={reload} className="h-full" />
        ) : (
          <Panel className="h-full">
            <PanelHeader title="Document" icon={<FileSearch />} />
            <Empty icon={<FileSearch />} title="Select a document"
              detail="Open a document to see its metadata, extracted passages with page and section, the original file, and verification and retention actions." />
          </Panel>
        )}
      </div>
    </div>
  );
}

export default function EvidenceCenterPage() {
  return <Suspense fallback={<Loading />}><EvidenceCenter /></Suspense>;
}
