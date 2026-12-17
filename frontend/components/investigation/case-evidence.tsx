"use client";
import { FileStack, Search } from "lucide-react";
import { useState } from "react";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { DocumentTable } from "@/components/documents/doc-table";
import { DocumentViewer } from "@/components/documents/document-viewer";
import { EvidenceSearch } from "@/components/documents/evidence-search";
import { UploadDialog } from "@/components/documents/upload-dialog";
import { useApi } from "@/lib/client-api";
import type { DocumentItem } from "@/lib/types";

/** Documents linked to this case (plus customer-level documents), case-scoped semantic search, and the viewer. */
export function CaseEvidence({ caseRef }: { caseRef: string }) {
  const { data, error, loading, reload } = useApi<DocumentItem[]>(`investigations/${caseRef}/evidence`);
  const [sel, setSel] = useState<{ uuid: string; chunk: number | null } | null>(null);
  return (
    <div className="grid grid-cols-12 gap-2">
      <div className="col-span-12 flex flex-col gap-2 xl:col-span-6">
        <Panel>
          <PanelHeader title="Evidence Packet" icon={<FileStack />} meta={data ? `${data.length} documents` : undefined}
            actions={<UploadDialog caseRef={caseRef} onUploaded={(d) => { void reload(); setSel({ uuid: d.doc_uuid, chunk: null }); }} />} />
          <PanelBody className="max-h-[320px]">
            {loading && !data && <Loading />}
            {error && <ErrorState message={error} onRetry={reload} className="m-2" />}
            {data?.length === 0 && <Empty title="No evidence documents linked" detail="Upload statements, correspondence or verification records for this case." />}
            {data && data.length > 0 && (
              <DocumentTable compact items={data} selected={sel?.uuid} onSelect={(d) => setSel({ uuid: d.doc_uuid, chunk: null })} />
            )}
          </PanelBody>
        </Panel>
        <Panel className="h-[300px]">
          <PanelHeader title="Search this case's evidence" icon={<Search />} meta="case + customer scope only" />
          <EvidenceSearch caseRef={caseRef} onOpen={(uuid, chunk) => setSel({ uuid, chunk })} />
        </Panel>
      </div>
      <div className="col-span-12 xl:col-span-6">
        {sel ? (
          <DocumentViewer key={sel.uuid} docUuid={sel.uuid} focusChunkId={sel.chunk} onChanged={reload} className="h-[640px]" />
        ) : (
          <Panel className="h-[640px]"><Empty title="Select a document" /></Panel>
        )}
      </div>
    </div>
  );
}
