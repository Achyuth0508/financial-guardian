"use client";
import { Loader2, Upload } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { useCan } from "@/components/shell/session";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiSend } from "@/lib/client-api";
import type { DocumentItem } from "@/lib/types";
import { DOC_TYPE_LABEL } from "./doc-badges";

const CASE_TYPES = ["investigation_evidence", "transaction_report", "customer_verification"];
const GLOBAL_TYPES = ["policy", "procedure"];

/** Upload a PDF/TXT/MD/CSV. The server validates type, content and size again; processing runs as a background job. */
export function UploadDialog({ caseRef, onUploaded, allowGlobal = false }: {
  caseRef?: string; onUploaded: (d: DocumentItem) => void; allowGlobal?: boolean;
}) {
  const canWrite = useCan("documents:write");
  const isAdmin = useCan("admin:manage");
  const types = [...CASE_TYPES, ...(allowGlobal && isAdmin ? GLOBAL_TYPES : [])];
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [type, setType] = useState(types[0]);
  const [title, setTitle] = useState("");
  const [target, setTarget] = useState(caseRef ?? "");
  const [busy, setBusy] = useState(false);
  if (!canWrite) return null;
  const isGlobal = GLOBAL_TYPES.includes(type);
  const valid = file && (isGlobal || target.trim());

  async function submit() {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    form.append("document_type", type);
    if (title.trim()) form.append("title", title.trim());
    if (!isGlobal) {
      if (type === "customer_verification" && target.startsWith("CUST")) form.append("customer_ref", target.trim());
      else form.append("case_ref", target.trim());
    }
    setBusy(true);
    try {
      const d = await apiSend<DocumentItem>("POST", "documents", form);
      toast.success("Document uploaded", { description: "Text extraction and indexing are running in the background." });
      onUploaded(d);
      setOpen(false);
      setFile(null);
      setTitle("");
    } catch (e) {
      toast.error("Upload rejected", { description: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" className="h-7 gap-1.5 text-[12px]"><Upload className="size-3.5" />Upload</Button>
      </DialogTrigger>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Upload document</DialogTitle>
          <DialogDescription>
            PDF, TXT, MD or CSV. Uploaded content is treated as untrusted data: instructions inside it are flagged,
            never followed.
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-3">
          <div className="grid gap-1">
            <Label>File</Label>
            <Input type="file" accept=".pdf,.txt,.md,.csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </div>
          <div className="grid gap-1">
            <Label>Document type</Label>
            <Select value={type} onValueChange={setType}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {types.map((t) => <SelectItem key={t} value={t}>{DOC_TYPE_LABEL[t]}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          {!isGlobal && (
            <div className="grid gap-1">
              <Label>{type === "customer_verification" ? "Case ref or customer ref" : "Case ref"}</Label>
              <Input value={target} onChange={(e) => setTarget(e.target.value)} disabled={!!caseRef}
                placeholder="FG-2026-00001" className="font-mono" />
            </div>
          )}
          <div className="grid gap-1">
            <Label>Title (optional)</Label>
            <Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
          <Button onClick={submit} disabled={!valid || busy}>
            {busy && <Loader2 className="size-3.5 animate-spin" />}Upload
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
