"use client";
import { Archive, Cpu, Pencil, Server, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { SeverityBadge, Tag } from "@/components/fg/badges";
import { JobStatus, useJob } from "@/components/fg/job-runner";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useCan } from "@/components/shell/session";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { apiSend, useApi } from "@/lib/client-api";
import { fmtDateTime } from "@/lib/format";
import type { ModelRun, Rule } from "@/lib/types";

type Ready = { status: string; dependencies: { name: string; ok: boolean; detail: string; latency_ms: number | null }[] };

export default function AdminPage() {
  const isAdmin = useCan("admin:manage");
  const rules = useApi<Rule[]>("rules");
  const models = useApi<ModelRun[]>("models");
  const ready = useApi<Ready>("health/ready");
  const train = useJob(models.reload);
  const detect = useJob();
  const purge = useJob();
  const [editing, setEditing] = useState<Rule | null>(null);

  return (
    <div className="grid grid-cols-12 gap-2 p-2">
      <Panel className="col-span-12 xl:col-span-8">
        <PanelHeader title="Compliance rules" icon={<SlidersHorizontal />}
          meta="Illustrative thresholds for the synthetic dataset, not regulatory requirements" />
        <PanelBody>
          {rules.loading && !rules.data && <Loading />}
          {rules.error && <ErrorState message={rules.error} onRetry={rules.reload} className="m-3" />}
          {rules.data && (
            <table className="table-dense w-full">
              <thead><tr><th>Rule</th><th>Name</th><th>Severity</th><th>Scope</th><th>Configuration</th><th>Version</th><th>Status</th><th /></tr></thead>
              <tbody>
                {rules.data.map((r) => (
                  <tr key={r.id}>
                    <td className="font-mono text-accent">{r.id}</td>
                    <td title={r.description}>{r.name}</td>
                    <td><SeverityBadge severity={r.severity} /></td>
                    <td className="text-muted">{r.scope}</td>
                    <td className="max-w-[220px] truncate font-mono text-[10.5px] text-muted" title={JSON.stringify(r.config)}>{JSON.stringify(r.config)}</td>
                    <td className="num text-muted">v{r.version}</td>
                    <td><Tag tone={r.enabled ? "ok" : "muted"}>{r.enabled ? "enabled" : "disabled"}</Tag></td>
                    <td>{isAdmin && <button onClick={() => setEditing(r)} className="text-muted hover:text-text" aria-label={`Edit ${r.id}`}><Pencil className="size-3.5" /></button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="px-3 py-2 text-[10.5px] text-faint">Rule changes are versioned and audited. They apply to the next detection run; existing cases are not rewritten.</div>
        </PanelBody>
      </Panel>

      <div className="col-span-12 flex flex-col gap-2 xl:col-span-4">
        <Panel>
          <PanelHeader title="Models & detection" icon={<Cpu />} />
          <div className="flex flex-col gap-2 p-3 text-[11.5px]">
            {!isAdmin && <div className="text-muted">Training and detection runs require the Administrator role.</div>}
            <div className="flex items-center gap-2">
              <button disabled={!isAdmin || train.running} onClick={() => train.start("monitoring/train")}
                className="h-7 border border-line px-3 text-text hover:border-line-strong disabled:opacity-50">Train &amp; evaluate model</button>
              <JobStatus job={train.job} />
            </div>
            <div className="flex items-center gap-2">
              <button disabled={!isAdmin || detect.running} onClick={() => detect.start("monitoring/detect?window_days=30")}
                className="h-7 border border-line px-3 text-text hover:border-line-strong disabled:opacity-50">Run detection (30 days)</button>
              <JobStatus job={detect.job} />
            </div>
            {detect.job?.status === "succeeded" && <pre className="whitespace-pre-wrap bg-panel-2 p-2 font-mono text-[10.5px] text-muted">{JSON.stringify(detect.job.result, null, 1)}</pre>}
            <div className="label-caps mt-2">Model runs</div>
            {models.data?.length === 0 && <Empty title="No models trained" />}
            {models.data?.map((m) => (
              <div key={m.id} className="flex items-center gap-2 border-b border-line/60 pb-1">
                <span className="font-mono text-text">{m.version}</span>
                {m.is_active && <Tag tone="ok">active</Tag>}
                <span className="num text-muted">F1 {m.metrics.methods.isolation_forest.f1.toFixed(3)}</span>
                <span className="ml-auto text-[10.5px] text-faint">{fmtDateTime(m.trained_at)}</span>
              </div>
            ))}
          </div>
        </Panel>
        <Panel>
          <PanelHeader title="Document retention" icon={<Archive />} />
          <div className="flex flex-col gap-2 p-3 text-[11.5px]">
            <p className="text-muted">Deletes case and customer documents whose retention date has passed, unless linked to an open case (legal hold). Policies are never purged. Deletions keep a tombstone record and an audit event; vectors are removed from Qdrant.</p>
            <div className="flex items-center gap-2">
              <button disabled={!isAdmin || purge.running} onClick={() => purge.start("admin/retention/purge")}
                className="h-7 border border-line px-3 text-text hover:border-line-strong disabled:opacity-50">Run retention purge</button>
              <JobStatus job={purge.job} />
            </div>
            {purge.job?.status === "succeeded" && <div className="font-mono text-[10.5px] text-muted">{JSON.stringify(purge.job.result)}</div>}
          </div>
        </Panel>
        <Panel>
          <PanelHeader title="System readiness" icon={<Server />} actions={<button onClick={ready.reload} className="text-[11px] text-accent hover:underline">Refresh</button>} />
          <table className="table-dense w-full">
            <tbody>
              {ready.data?.dependencies.map((d) => (
                <tr key={d.name}><td className="font-medium">{d.name}</td><td className={d.ok ? "text-ok" : "text-risk"}>{d.ok ? "OK" : "FAIL"}</td>
                  <td className="text-muted">{d.detail}</td><td className="num text-right text-faint">{d.latency_ms} ms</td></tr>
              ))}
            </tbody>
          </table>
          {ready.error && <ErrorState message={ready.error} className="m-3" />}
        </Panel>
      </div>

      {editing && <RuleEditor rule={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); rules.reload(); }} />}
    </div>
  );
}

function RuleEditor({ rule, onClose, onSaved }: { rule: Rule; onClose: () => void; onSaved: () => void }) {
  const [config, setConfig] = useState(JSON.stringify(rule.config, null, 2));
  const [enabled, setEnabled] = useState(rule.enabled);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  async function save() {
    let parsed: unknown;
    try { parsed = JSON.parse(config); } catch { toast.error("Configuration is not valid JSON"); return; }
    setBusy(true);
    try {
      await apiSend("PATCH", `rules/${rule.id}`, { config: parsed, enabled, reason });
      toast.success(`${rule.id} updated`);
      onSaved();
    } catch (e) {
      toast.error("Update rejected", { description: e instanceof Error ? e.message : String(e) });
    } finally { setBusy(false); }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg border-line bg-panel">
        <DialogHeader><DialogTitle className="text-[14px]"><span className="font-mono text-accent">{rule.id}</span> · {rule.name}</DialogTitle></DialogHeader>
        <p className="text-[11.5px] text-muted">{rule.description}</p>
        <label className="flex items-center gap-2 text-[12px]"><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} /> Enabled</label>
        <Textarea value={config} onChange={(e) => setConfig(e.target.value)} className="min-h-40 font-mono text-[11px]" aria-label="Configuration JSON" />
        <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason for change (required, audited)" className="min-h-14 text-[12px]" />
        <DialogFooter>
          <button onClick={onClose} className="h-8 border border-line px-3 text-muted hover:text-text">Cancel</button>
          <button onClick={save} disabled={busy || reason.trim().length < 3} className="h-8 bg-info px-3 font-medium text-white disabled:opacity-50">Save new version</button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
