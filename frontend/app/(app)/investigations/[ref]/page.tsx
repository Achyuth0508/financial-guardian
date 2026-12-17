"use client";
import { ArrowLeft, Bot, Download, FileStack, History, LineChart, ListTree, ShieldAlert, User } from "lucide-react";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { ActionDialog } from "@/components/fg/action-dialog";
import { DemoBadge, PriorityBar, RiskBadge, SeverityBadge, SourceBadge, StatusBadge, Tag } from "@/components/fg/badges";
import { Panel, PanelBody, PanelHeader } from "@/components/fg/panel";
import { Empty, ErrorState, Loading } from "@/components/fg/states";
import { ActivityChart } from "@/components/investigation/activity-chart";
import { TransactionsTable } from "@/components/investigation/transactions-table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CaseEvidence } from "@/components/investigation/case-evidence";
import { InvestigationAiTab } from "@/components/agent/investigation-ai-tab";
import { useApi } from "@/lib/client-api";
import { ACTION_LABEL, STATUS_LABEL, fmtCountdown, fmtDate, fmtDateTime, fmtMoney } from "@/lib/format";
import type { CaseDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

const PRIMARY = ["approve", "resolve_escalation", "request_information", "escalate"];

function KV({ k, v }: { k: string; v: React.ReactNode }) {
  return (<><dt className="text-muted">{k}</dt><dd className="truncate text-text">{v}</dd></>);
}

export default function InvestigationPage({ params }: { params: Promise<{ ref: string }> }) {
  const { ref } = use(params);
  const { data: d, error, loading, reload } = useApi<CaseDetail>(`investigations/${ref}`);
  const [action, setAction] = useState<string | null>(null);
  const [tab, setTab] = useState("overview");
  // Citation links (#txn-<id>) open the Transactions tab at that row.
  useEffect(() => {
    const sync = () => { if (window.location.hash.startsWith("#txn-")) setTab("transactions"); };
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  if (loading && !d) return <Loading className="h-full" label="Loading investigation" />;
  if (error) return <div className="p-4"><ErrorState message={error} onRetry={reload} /></div>;
  if (!d) return null;
  const c = d.case;
  const rules = d.indicators.filter((i) => i.source === "rule");
  const ml = d.indicators.filter((i) => i.source === "ml");
  const sla = d.escalation?.status === "open" ? fmtCountdown(d.escalation.due_at) : null;

  return (
    <div className="flex flex-col gap-2 p-2">
      {/* Case header */}
      <div className="border border-line bg-panel">
        <div className="flex flex-wrap items-center gap-3 px-3 py-2.5">
          <Link href="/review-queue" className="text-muted hover:text-text" aria-label="Back to queue"><ArrowLeft className="size-4" /></Link>
          <h1 className="font-mono text-[15px] font-semibold text-text-strong">{c.case_ref}</h1>
          <StatusBadge status={c.status} /><RiskBadge risk={c.risk_category} />
          <PriorityBar score={c.priority_score} risk={c.risk_category} />
          <span className="text-muted">{c.review_type}</span>
          {sla && <Tag tone={sla.overdue ? "risk" : "warn"}>Escalation SLA {sla.text}</Tag>}
          <DemoBadge className="ml-1" />
          <div className="ml-auto flex flex-wrap gap-1.5">
            {["pdf", "json"].map((f) => (
              <a key={f} href={`/api/proxy/investigations/${c.case_ref}/report?format=${f}`} download
                className="flex h-7 items-center gap-1 border border-line px-2 text-[12px] uppercase text-muted hover:text-text" title={`Export report (${f})`}>
                <Download className="size-3" />{f}
              </a>
            ))}
            {d.available_actions.map((a) => (
              <button key={a} onClick={() => setAction(a)}
                className={cn("h-7 border px-2.5 text-[12px]",
                  a === "approve" || a === "resolve_escalation" ? "border-ok/50 text-ok hover:bg-ok/10"
                    : a === "escalate" ? "border-risk/50 text-risk hover:bg-risk/10"
                      : a === "request_information" ? "border-warn/50 text-warn hover:bg-warn/10"
                        : "border-line text-text hover:border-line-strong",
                  !PRIMARY.includes(a) && "text-muted")}>
                {ACTION_LABEL[a]}
              </button>
            ))}
            {d.available_actions.length === 0 && <span className="text-[11px] text-muted">No actions available for your role in this status.</span>}
          </div>
        </div>
        <div className="border-t border-line px-3 py-1.5 text-[11.5px] text-text">{c.title}</div>
      </div>

      <Tabs value={tab} onValueChange={setTab} className="gap-2">
        <TabsList className="h-8 rounded-none border border-line bg-panel p-0">
          {[["overview", "Overview", LineChart], ["transactions", `Transactions (${d.flagged_transactions.length})`, ListTree],
            ["indicators", `Risk Indicators (${d.indicators.length})`, ShieldAlert], ["ai", "AI Investigation", Bot],
            ["evidence", "Evidence", FileStack], ["history", `History (${d.actions.length})`, History]].map(([v, l, Icon]) => {
            const I = Icon as typeof Bot;
            return (
              <TabsTrigger key={v as string} value={v as string}
                className="h-full gap-1.5 rounded-none px-3 text-[12px] data-[state=active]:bg-info/10 data-[state=active]:text-text-strong data-[state=active]:shadow-[inset_0_-2px_0_0_var(--color-accent)]">
                <I className="size-3.5" />{l as string}
              </TabsTrigger>
            );
          })}
        </TabsList>

        <TabsContent value="overview" className="grid grid-cols-12 gap-2">
          <Panel className="col-span-12 lg:col-span-3">
            <PanelHeader title="Customer" icon={<User />} />
            <dl className="grid grid-cols-[120px_1fr] gap-x-2 gap-y-1.5 p-3 text-[11.5px]">
              <KV k="Reference" v={<span className="font-mono">{d.customer.external_ref}</span>} />
              <KV k="Name (synthetic)" v={d.customer.full_name} />
              <KV k="Segment" v={d.customer.segment.replace("_", " ")} />
              <KV k="Country" v={d.customer.country} />
              <KV k="Customer rating" v={<Tag tone={d.customer.risk_rating === "high" ? "risk" : d.customer.risk_rating === "medium" ? "warn" : "muted"} className="uppercase">{d.customer.risk_rating}</Tag>} />
              <KV k="Onboarded" v={fmtDate(d.customer.onboarded_at)} />
              <KV k="Occupation" v={d.customer.occupation ?? <span className="text-warn">Missing</span>} />
              <KV k="Expected volume" v={d.customer.expected_monthly_volume ? `${fmtMoney(Number(d.customer.expected_monthly_volume))} / mo` : "—"} />
              <KV k="Expected count" v={d.customer.expected_monthly_txn_count ? `${d.customer.expected_monthly_txn_count} / mo` : "—"} />
              <KV k="Missing KYC" v={d.customer.missing_fields.length ? <span className="text-warn">{d.customer.missing_fields.join(", ")}</span> : <span className="text-ok">None</span>} />
            </dl>
          </Panel>
          <Panel className="col-span-12 h-[300px] lg:col-span-6">
            <PanelHeader title="Customer activity (90 days)" icon={<LineChart />}
              meta={d.detection_window_start ? `Detection window ${fmtDate(d.detection_window_start)} – ${fmtDate(d.detection_window_end!)}` : undefined} />
            <div className="min-h-0 flex-1 p-2"><ActivityChart data={d.activity} /></div>
          </Panel>
          <Panel className="col-span-12 lg:col-span-3">
            <PanelHeader title="Indicator summary" icon={<ShieldAlert />} />
            <div className="flex flex-col gap-2 p-3 text-[11.5px]">
              {Object.entries(rules.reduce<Record<string, { n: number; sev: string; title: string }>>((acc, i) => {
                const k = i.rule_id!; acc[k] = { n: (acc[k]?.n ?? 0) + 1, sev: i.severity, title: i.title }; return acc;
              }, {})).map(([rid, v]) => (
                <div key={rid} className="flex items-center gap-2">
                  <Tag className="font-mono">{rid}</Tag><span className="min-w-0 flex-1 truncate text-text" title={v.title}>{v.title}</span>
                  <SeverityBadge severity={v.sev} /><span className="num w-5 text-right text-muted">{v.n}</span>
                </div>
              ))}
              {ml.length > 0 && (
                <div className="flex items-center gap-2 border-t border-line pt-2">
                  <SourceBadge source="ml" /><span className="flex-1 text-text">Isolation Forest anomalies</span>
                  <span className="num w-5 text-right text-muted">{ml.length}</span>
                </div>
              )}
              <p className="text-[10.5px] text-faint">Rule hits are deterministic policy checks. ML anomalies measure statistical rarity. They are shown separately and are not combined into a single verdict.</p>
            </div>
          </Panel>
        </TabsContent>

        <TabsContent value="transactions">
          <Panel><PanelBody><TransactionsTable txns={d.flagged_transactions} indicators={d.indicators} /></PanelBody></Panel>
        </TabsContent>

        <TabsContent value="indicators" className="grid grid-cols-12 gap-2">
          {([["Rule-based indicators (deterministic)", rules], ["ML anomaly indicators (statistical)", ml]] as const).map(([title, list]) => (
            <Panel key={title} className="col-span-12 lg:col-span-6">
              <PanelHeader title={title} meta={`${list.length}`} />
              <PanelBody className="max-h-[520px]">
                {list.length === 0 && <Empty title="None" />}
                {list.map((i) => (
                  <div key={i.id} className="border-b border-line/70 px-3 py-2">
                    <div className="flex items-center gap-2">
                      <SourceBadge source={i.source} />
                      {i.rule_id && <span className="font-mono text-accent">{i.rule_id}</span>}
                      <span className="text-text">{i.title}</span>
                      <SeverityBadge severity={i.severity} />
                      {i.transaction_id && <a href={`#txn-${i.transaction_id}`} className="ml-auto font-mono text-[11px] text-accent hover:underline">txn {i.transaction_id}</a>}
                    </div>
                    <div className="mt-0.5 text-[11.5px] text-muted">{i.detail}</div>
                  </div>
                ))}
              </PanelBody>
            </Panel>
          ))}
        </TabsContent>

        <TabsContent value="ai">
          <InvestigationAiTab caseRef={ref} />
        </TabsContent>

        <TabsContent value="evidence">
          <CaseEvidence caseRef={ref} />
        </TabsContent>

        <TabsContent value="history" className="grid grid-cols-12 gap-2">
          <Panel className="col-span-12 lg:col-span-8">
            <PanelHeader title="Reviewer actions" icon={<History />} />
            <PanelBody>
              {d.actions.length === 0 && <Empty title="No reviewer actions yet" />}
              <ol className="relative ml-4 border-l border-line">
                {d.actions.map((a) => (
                  <li key={a.id} className="relative py-2 pl-4 pr-3">
                    <span className="absolute -left-[4.5px] top-3.5 size-2 rounded-full bg-accent" />
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-text-strong">{ACTION_LABEL[a.action] ?? a.action}</span>
                      <span className="text-muted">by {a.reviewer.full_name}</span>
                      {a.previous_status !== a.new_status && <span className="text-[11px] text-muted">{STATUS_LABEL[a.previous_status]} → {STATUS_LABEL[a.new_status]}</span>}
                      {a.outcome && <Tag tone="ok">{d.outcomes[a.outcome] ?? a.outcome}</Tag>}
                      <span className="ml-auto text-[11px] text-faint">{fmtDateTime(a.created_at)}</span>
                    </div>
                    <div className="mt-0.5 text-[11.5px] text-text">{a.reason}</div>
                    {a.notes && <div className="mt-0.5 text-[11px] text-muted">Note: {a.notes}</div>}
                  </li>
                ))}
              </ol>
            </PanelBody>
          </Panel>
          <Panel className="col-span-12 lg:col-span-4">
            <PanelHeader title="Escalation" icon={<ShieldAlert />} />
            {!d.escalation && <Empty title="Not escalated" />}
            {d.escalation && (
              <dl className="grid grid-cols-[100px_1fr] gap-x-2 gap-y-1.5 p-3 text-[11.5px]">
                <KV k="Status" v={d.escalation.status} />
                <KV k="Raised by" v={d.escalation.raised_by.full_name} />
                <KV k="Raised" v={fmtDateTime(d.escalation.created_at)} />
                <KV k="SLA deadline" v={fmtDateTime(d.escalation.due_at)} />
                <KV k="Reason" v={<span className="whitespace-normal">{d.escalation.reason}</span>} />
                {d.escalation.resolution && <KV k="Resolution" v={<span className="whitespace-normal">{d.escalation.resolution}</span>} />}
              </dl>
            )}
          </Panel>
        </TabsContent>
      </Tabs>

      <ActionDialog caseRef={c.case_ref} action={action} outcomes={d.outcomes} open={action !== null}
        onOpenChange={(o) => !o && setAction(null)} onDone={reload} />
    </div>
  );
}
