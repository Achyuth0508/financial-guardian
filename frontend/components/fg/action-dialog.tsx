"use client";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { apiSend } from "@/lib/client-api";
import { ACTION_LABEL, STATUS_LABEL } from "@/lib/format";
import type { ReviewAction } from "@/lib/types";

const NEEDS_OUTCOME = new Set(["approve", "resolve_escalation"]);
const CONSEQUENCE: Record<string, string> = {
  approve: "This closes the case with the selected outcome. It is recorded under your name.",
  resolve_escalation: "This closes the escalated case with the selected outcome. It is recorded under your name.",
  escalate: "This escalates the case to senior review and starts the configured SLA deadline.",
  request_information: "The case moves to 'More Info Required' until information is received.",
};

/** Every human decision goes through this dialog: reason required, explicit confirmation. */
export function ActionDialog({ caseRef, action, outcomes, open, onOpenChange, onDone }: {
  caseRef: string; action: string | null; outcomes: Record<string, string>;
  open: boolean; onOpenChange: (o: boolean) => void; onDone: () => void;
}) {
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [outcome, setOutcome] = useState<string>("");
  const [busy, setBusy] = useState(false);
  if (!action) return null;
  const current: string = action; // narrowed copy for use inside the async handler
  const needsOutcome = NEEDS_OUTCOME.has(action);
  const valid = reason.trim().length >= 3 && (!needsOutcome || outcome);

  async function submit() {
    setBusy(true);
    try {
      const r = await apiSend<ReviewAction>("POST", `investigations/${caseRef}/actions`, {
        action: current, reason, notes: notes || null, outcome: needsOutcome ? outcome : null,
      });
      toast.success(`${ACTION_LABEL[current]}: ${caseRef}`, {
        description: r.previous_status === r.new_status ? "Recorded" : `${STATUS_LABEL[r.previous_status]} → ${STATUS_LABEL[r.new_status]}`,
      });
      setReason(""); setNotes(""); setOutcome("");
      onOpenChange(false);
      onDone();
    } catch (e) {
      toast.error("Action rejected", { description: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md border-line bg-panel">
        <DialogHeader>
          <DialogTitle className="text-[14px]">{ACTION_LABEL[action]} · <span className="font-mono text-accent">{caseRef}</span></DialogTitle>
          <DialogDescription className="text-[12px]">{CONSEQUENCE[action] ?? "This action is recorded in the case history and audit log."}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          {needsOutcome && (
            <div className="flex flex-col gap-1.5">
              <Label className="label-caps">Outcome</Label>
              <Select value={outcome} onValueChange={setOutcome}>
                <SelectTrigger className="h-8 text-[12px]"><SelectValue placeholder="Select a review outcome" /></SelectTrigger>
                <SelectContent>
                  {Object.entries(outcomes).map(([k, v]) => <SelectItem key={k} value={k} className="text-[12px]">{v}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          )}
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="reason" className="label-caps">Reason (required)</Label>
            <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000}
              placeholder="Explain the basis for this decision" className="min-h-20 text-[12px]" />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="notes" className="label-caps">Notes (optional)</Label>
            <Textarea id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={4000} className="min-h-14 text-[12px]" />
          </div>
        </div>
        <DialogFooter>
          <button onClick={() => onOpenChange(false)} className="h-8 border border-line px-3 text-muted hover:text-text">Cancel</button>
          <button disabled={!valid || busy} onClick={submit}
            className="flex h-8 items-center gap-2 bg-info px-3 font-medium text-white hover:bg-info/90 disabled:opacity-50">
            {busy && <Loader2 className="size-3.5 animate-spin" />} Confirm
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
