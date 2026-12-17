"use client";
import { Bot, Loader2, Play, ScrollText, Workflow } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { apiSend } from "@/lib/client-api";
import { fmtDateTime, humanize } from "@/lib/format";
import { AgentReportView } from "./agent-report";
import { AgentTrace } from "./agent-trace";
import { useAgentRuns } from "./use-agent";

const RUN_TONE: Record<string, "ok" | "warn" | "risk" | "info" | "muted"> = {
  queued: "info", running: "info", awaiting_review: "warn", reviewed: "ok", failed: "risk",
};

export function RunStatus({ status }: { status: string }) {
  return <Tag tone={RUN_TONE[status] ?? "muted"}>{status === "running" && <Loader2 className="size-3 animate-spin" />}{humanize(status)}</Tag>;
}

export function InvestigationAiTab({ caseRef }: { caseRef: string }) {
  const { runs, detail, error, starting, start, reload, select, active } = useAgentRuns(caseRef);
  const canRun = useCan("cases:review");
  const [verdict, setVerdict] = useState("useful");
  const [note, setNote] = useState("");

  async function review() {
    if (!detail) return;
    try {
      await apiSend("POST", `agent/runs/${detail.id}/review`, { verdict, note });
      toast.success("Assessment recorded", { description: "This rates the AI output only; case decisions use the approval lane." });
      setNote("");
      await reload();
    } catch (e) {
      toast.error("Not recorded", { description: e instanceof Error ? e.message : String(e) });
    }
  }

  return (
    <div className="grid grid-cols-12 gap-2">
      <Panel className="col-span-12">
        <PanelHeader title="AI Investigation (LangGraph)" icon={<Bot />}
          meta={detail ? `run #${detail.id} · ${detail.model ?? "model pending"} · ${detail.prompt_version}` : undefined}
          actions={<>
            {runs && runs.length > 1 && (
              <select className="h-7 border border-line bg-panel-2 px-1.5 text-[11.5px]" value={detail?.id ?? ""}
                onChange={(e) => select(Number(e.target.value))} aria-label="Run">
                {runs.map((r) => <option key={r.id} value={r.id}>#{r.id} · {fmtDateTime(r.created_at)} · {r.status}</option>)}
              </select>
            )}
            {canRun && (
              <Button size="sm" className="h-7 gap-1.5 text-[12px]" disabled={starting || active} onClick={start}>
                {starting || active ? <Loader2 className="size-3.5 animate-spin" /> : <Play className="size-3.5" />}
                {active ? "Running…" : "Run AI investigation"}
              </Button>
            )}
          </>} />
        {detail && (
          <div className="flex flex-wrap items-center gap-3 border-b border-line px-3 py-1.5 text-[11px] text-muted">
            <RunStatus status={detail.status} />
            <span>started by {detail.started_by}</span>
            {detail.finished_at && detail.started_at && <span>{Math.round((+new Date(detail.finished_at) - +new Date(detail.started_at)) / 1000)} s</span>}
            <span>{detail.tool_call_count} model-chosen tool calls</span>
            {detail.error && <span className="text-risk">{detail.error}</span>}
          </div>
        )}
      </Panel>
      {error && <ErrorState message={error} onRetry={reload} className="col-span-12" />}
      {!runs && !error && <div className="col-span-12"><Loading /></div>}
      {runs && runs.length === 0 && (
        <Panel className="col-span-12"><Empty icon={<Bot />} title="No AI investigation has been run"
          detail="The workflow gathers the customer profile, baseline, anomalies and the policy for each triggered rule, lets the model call further read-only tools, then writes a report whose every citation is validated. It cannot change the case." /></Panel>
      )}
      {detail && (
        <>
          <Panel className="col-span-12 xl:col-span-7">
            <PanelHeader title="Validated report" icon={<ScrollText />} />
            <PanelBody className="p-3">
              {detail.report ? <AgentReportView run={detail} /> : active ? <Loading label="Investigation in progress" /> :
                <Empty title="No report" detail={detail.error ?? "The run did not produce a report."} />}
              {detail.report && (
                <div className="mt-3 border-t border-line pt-3">
                  <div className="label-caps mb-1.5">Your assessment of this AI output</div>
                  {detail.reviews.map((r, i) => (
                    <div key={i} className="mb-1 text-[11.5px] text-muted"><Tag>{humanize(r.verdict)}</Tag> {r.reviewer}: {r.note}</div>
                  ))}
                  {canRun && (
                    <div className="flex flex-col gap-1.5">
                      <div className="flex gap-1.5">
                        {["useful", "partially_useful", "incorrect"].map((v) => (
                          <button key={v} onClick={() => setVerdict(v)}
                            className={`h-7 border px-2 text-[11.5px] ${verdict === v ? "border-accent text-accent" : "border-line text-muted"}`}>{humanize(v)}</button>
                        ))}
                      </div>
                      <Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} placeholder="What was right or wrong? (required)" />
                      <Button size="sm" variant="outline" className="h-7 w-fit text-[12px]" disabled={note.trim().length < 5} onClick={review}>Record assessment</Button>
                    </div>
                  )}
                </div>
              )}
            </PanelBody>
          </Panel>
          <Panel className="col-span-12 xl:col-span-5">
            <PanelHeader title="Execution trace" icon={<Workflow />} meta={active ? "live" : undefined} />
            <PanelBody className="p-2"><AgentTrace run={detail} /></PanelBody>
          </Panel>
        </>
      )}
    </div>
  );
}
