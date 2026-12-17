"use client";
import { BookOpenCheck, MessageSquareText, Scale } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { DocStatusBadge } from "@/components/documents/doc-badges";
import { DocumentViewer } from "@/components/documents/document-viewer";
import { PolicyAssistant } from "@/components/documents/policy-assistant";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { useApi } from "@/lib/client-api";
import type { DocumentItem } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function PoliciesPage() {
  const { data, error, loading, reload } = useApi<DocumentItem[]>("policies");
  const [sel, setSel] = useState<{ uuid: string; chunk: number | null } | null>(null);

  return (
    <div className="grid h-full grid-cols-12 gap-2 p-2">
      <div className="col-span-12 flex min-h-0 flex-col gap-2 lg:col-span-5">
        <Panel className="shrink-0">
          <PanelHeader title="Policy Library" icon={<Scale />} meta={data ? `${data.length} documents` : undefined}
            actions={<UploadDialog allowGlobal onUploaded={() => void reload()} />} />
          <div className="border-b border-line bg-warn/5 px-3 py-1.5 text-[11px] text-muted">
            Synthetic internal policies for this demo. Thresholds are illustrative, not regulatory requirements.
            Rule thresholds are configured under <Link href="/admin" className="text-accent hover:underline">Admin</Link>.
          </div>
          <PanelBody className="max-h-[260px]">
            {loading && !data && <Loading />}
            {error && <ErrorState message={error} onRetry={reload} className="m-2" />}
            {data?.length === 0 && <Empty title="No policies indexed" detail="Run the document seed or upload a policy (administrators)." />}
            {data?.map((d) => (
              <button key={d.doc_uuid} onClick={() => setSel({ uuid: d.doc_uuid, chunk: null })}
                className={cn("flex w-full items-center gap-2 border-b border-line/70 px-3 py-1.5 text-left hover:bg-panel-3/60",
                  sel?.uuid === d.doc_uuid && "bg-accent/10")}>
                <BookOpenCheck className="size-3.5 shrink-0 text-muted" />
                <span className="min-w-0 flex-1 truncate text-text">{d.title}</span>
                <Tag>{d.document_type}</Tag>
                <span className="text-[10.5px] text-muted">{d.chunk_count ?? "-"} passages</span>
                <DocStatusBadge status={d.status} />
              </button>
            ))}
          </PanelBody>
        </Panel>
        <Panel className="min-h-[380px] flex-1">
          <PanelHeader title="Internal Policy Assistant" icon={<MessageSquareText />} meta="retrieval-grounded" />
          <PanelBody className="flex flex-col p-3">
            <PolicyAssistant onOpenSource={(uuid, chunk) => setSel({ uuid, chunk })} />
          </PanelBody>
        </Panel>
      </div>
      <div className="col-span-12 min-h-0 lg:col-span-7">
        {sel ? (
          <DocumentViewer key={sel.uuid} docUuid={sel.uuid} focusChunkId={sel.chunk} onChanged={reload} className="h-full" />
        ) : (
          <Panel className="h-full">
            <PanelHeader title="Document" icon={<BookOpenCheck />} />
            <Empty icon={<BookOpenCheck />} title="Select a policy or a citation"
              detail="Citations in assistant answers open the exact passage they quote." />
          </Panel>
        )}
      </div>
    </div>
  );
}
