"use client";
import { FlaskConical } from "lucide-react";
import { Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { useApi } from "@/lib/client-api";
import { fmtDateTime, fmtPct, humanize } from "@/lib/format";
import type { MethodMetrics, ModelRun } from "@/lib/types";

const METHODS: [string, string][] = [
  ["isolation_forest", "Isolation Forest"], ["rules_engine", "Rules engine (behavioural rules)"],
  ["union", "Union (either flags)"], ["intersection", "Intersection (both flag)"],
];

function Confusion({ m }: { m: MethodMetrics }) {
  const c = m.confusion_matrix;
  const cell = "num border border-line px-2 py-1 text-right";
  return (
    <table className="text-[11px]">
      <thead><tr className="text-muted"><th /><th className="px-2 font-normal">Pred. normal</th><th className="px-2 font-normal">Pred. anomaly</th></tr></thead>
      <tbody>
        <tr><td className="pr-2 text-muted">True normal</td><td className={cell}>{c.tn.toLocaleString()}</td><td className={`${cell} text-warn`}>{c.fp}</td></tr>
        <tr><td className="pr-2 text-muted">True anomaly</td><td className={`${cell} text-risk`}>{c.fn}</td><td className={`${cell} text-ok`}>{c.tp}</td></tr>
      </tbody>
    </table>
  );
}

export function ModelEvaluation() {
  const { data, error, loading, reload } = useApi<ModelRun[]>("models");
  const run = data?.find((r) => r.is_active) ?? data?.[0];
  const m = run?.metrics.methods;
  const patterns = m ? Object.keys(m.isolation_forest.per_pattern_recall ?? {}) : [];
  return (
    <div className="grid grid-cols-12 gap-2">
      <Panel className="col-span-12">
        <PanelHeader title="Model evaluation" icon={<FlaskConical />}
          meta={run ? `${run.version} · trained ${fmtDateTime(run.trained_at)}` : undefined}
          actions={run && <>
            <Tag tone="warn">Synthetic labels</Tag>
            {run.mlflow_run_id && <a className="text-[11px] text-accent hover:underline" href={`http://localhost:5000/#/experiments/1/runs/${run.mlflow_run_id}`} target="_blank" rel="noreferrer">MLflow run ↗</a>}
          </>} />
        <PanelBody className="p-3">
          {loading && !data && <Loading />}
          {error && <ErrorState message={error} onRetry={reload} />}
          {data && !run && <Empty title="No model trained yet" detail="An administrator can train one from the Admin page." />}
          {run && m && (
            <div className="flex flex-col gap-4">
              <p className="max-w-4xl text-[11.5px] text-muted">
                Evaluated on a held-out <b className="text-text">time-based test window</b> ({String(run.metrics.split.test_rows).toLocaleString()} transactions after {String(run.metrics.split.train_end).slice(0, 10)}).
                Labels come from patterns injected by the synthetic data generator, so these numbers show how well each method recovers
                <i> those </i>patterns. They are not estimates of real-world fraud-detection performance. The model threshold was set without labels
                (top {fmtPct(Number(run.params.contamination), 0)} of training scores).
              </p>
              <table className="table-dense w-full max-w-5xl">
                <thead><tr><th>Method</th><th className="text-right">Precision</th><th className="text-right">Recall</th><th className="text-right">F1</th><th className="text-right">PR-AUC</th><th className="text-right">Flagged</th><th className="text-right">TP</th><th className="text-right">FP</th><th className="text-right">FN</th></tr></thead>
                <tbody>
                  {METHODS.map(([k, label]) => {
                    const x = m[k];
                    return (
                      <tr key={k}>
                        <td className="text-text">{label}</td>
                        <td className="num text-right">{x.precision.toFixed(3)}</td>
                        <td className="num text-right">{x.recall.toFixed(3)}</td>
                        <td className="num text-right font-semibold text-text-strong">{x.f1.toFixed(3)}</td>
                        <td className="num text-right">{x.pr_auc === null ? <span className="text-faint" title="PR-AUC needs a continuous score; rules produce yes/no.">n/a</span> : x.pr_auc.toFixed(3)}</td>
                        <td className="num text-right text-muted">{(x.confusion_matrix.tp + x.confusion_matrix.fp).toLocaleString()}</td>
                        <td className="num text-right text-ok">{x.confusion_matrix.tp}</td>
                        <td className="num text-right text-warn">{x.confusion_matrix.fp}</td>
                        <td className="num text-right text-risk">{x.confusion_matrix.fn}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div>
                  <div className="label-caps mb-1.5">Recall per injected pattern</div>
                  <table className="table-dense w-full">
                    <thead><tr><th>Pattern</th><th className="text-right">Positives</th>{METHODS.slice(0, 2).map(([k, l]) => <th key={k} className="text-right">{l.split(" (")[0]}</th>)}</tr></thead>
                    <tbody>
                      {patterns.map((p) => (
                        <tr key={p}>
                          <td className="text-text">{humanize(p)}</td>
                          <td className="num text-right text-muted">{m.isolation_forest.per_pattern_recall![p].positives}</td>
                          {METHODS.slice(0, 2).map(([k]) => {
                            const r = m[k].per_pattern_recall![p].recall ?? 0;
                            return (
                              <td key={k} className="num text-right">
                                <div className="flex items-center justify-end gap-2">
                                  <div className="h-1 w-16 bg-panel-3"><div className="h-full bg-info" style={{ width: `${r * 100}%` }} /></div>
                                  <span className="w-10">{fmtPct(r, 0)}</span>
                                </div>
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  {METHODS.map(([k, label]) => (
                    <div key={k}><div className="label-caps mb-1">{label.split(" (")[0]}</div><Confusion m={m[k]} /></div>
                  ))}
                </div>
              </div>
              {run.metrics.mlflow_error && <div className="text-[11px] text-warn">MLflow logging failed for this run: {run.metrics.mlflow_error}</div>}
            </div>
          )}
        </PanelBody>
      </Panel>
    </div>
  );
}
