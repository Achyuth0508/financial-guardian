import { FileSearch } from "lucide-react";
import { Panel, PanelHeader } from "@/components/fg/panel";
import { Empty } from "@/components/fg/states";

export default function EvidenceCenterPage() {
  return (
    <div className="p-2">
      <Panel>
        <PanelHeader title="Evidence Center" icon={<FileSearch />} />
        <Empty icon={<FileSearch />} title="Evidence Center not built yet"
          detail="Document upload, text extraction, chunking and vector search with Qdrant are not built yet. No documents are stored." />
      </Panel>
    </div>
  );
}
