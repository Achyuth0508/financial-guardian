import { STATUS_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";

type Tone = "ok" | "warn" | "risk" | "info" | "muted";
const TONE: Record<Tone, string> = {
  ok: "border-ok/40 bg-ok/10 text-ok",
  warn: "border-warn/40 bg-warn/10 text-warn",
  risk: "border-risk/45 bg-risk/10 text-risk",
  info: "border-info/40 bg-info/10 text-info",
  muted: "border-line-strong bg-panel-3 text-muted",
};

export function Tag({ tone = "muted", className, children }: { tone?: Tone; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex h-[18px] items-center gap-1 whitespace-nowrap rounded-[2px] border px-1.5 text-[10.5px] font-medium leading-none", TONE[tone], className)}>
      {children}
    </span>
  );
}

export function Dot({ tone }: { tone: Tone }) {
  const c = { ok: "bg-ok", warn: "bg-warn", risk: "bg-risk", info: "bg-info", muted: "bg-faint" }[tone];
  return <span className={cn("inline-block size-1.5 shrink-0 rounded-full", c)} />;
}

export const riskTone = (r: string): Tone => (r === "high" ? "risk" : r === "elevated" ? "warn" : "info");
export const severityTone = (s: string): Tone => (s === "high" ? "risk" : s === "medium" ? "warn" : "info");

export function RiskBadge({ risk }: { risk: string }) {
  return <Tag tone={riskTone(risk)} className="uppercase tracking-wide">{risk}</Tag>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  return <Tag tone={severityTone(severity)} className="uppercase tracking-wide">{severity}</Tag>;
}

const STATUS_TONE: Record<string, Tone> = {
  new: "info", under_investigation: "info", awaiting_human_review: "warn",
  more_information_required: "warn", escalated: "risk", closed: "ok",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <Tag tone={STATUS_TONE[status] ?? "muted"}>
      <Dot tone={STATUS_TONE[status] ?? "muted"} />
      {STATUS_LABEL[status] ?? status}
    </Tag>
  );
}

export function SourceBadge({ source }: { source: "rule" | "ml" }) {
  return source === "rule"
    ? <Tag tone="muted" className="font-mono">RULE</Tag>
    : <Tag tone="info" className="font-mono">ML</Tag>;
}

export function DemoBadge({ className }: { className?: string }) {
  return <Tag tone="warn" className={cn("uppercase tracking-wider", className)}>Synthetic data</Tag>;
}

/** Priority score bar: triage ordering, not a probability. */
export function PriorityBar({ score, risk }: { score: number; risk: string }) {
  const c = risk === "high" ? "bg-risk" : risk === "elevated" ? "bg-warn" : "bg-info";
  return (
    <div className="flex items-center gap-2" title="Deterministic triage priority (0–100). Not a probability.">
      <span className="num w-7 text-right font-semibold text-text-strong">{Math.floor(score)}</span>
      <div className="h-1 w-14 bg-panel-3"><div className={cn("h-full", c)} style={{ width: `${Math.min(100, score)}%` }} /></div>
    </div>
  );
}
