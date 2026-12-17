import { cn } from "@/lib/utils";

/** The basic surface of the command center: flat, thin border, compact header. */
export function Panel({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <section className={cn("flex min-h-0 flex-col border border-line bg-panel shadow-[0_1px_0_0_rgba(0,0,0,0.35)]", className)}>
      {children}
    </section>
  );
}

export function PanelHeader({
  title, icon, meta, actions, className,
}: { title: string; icon?: React.ReactNode; meta?: React.ReactNode; actions?: React.ReactNode; className?: string }) {
  return (
    <header className={cn("flex h-9 shrink-0 items-center gap-2 border-b border-line bg-panel-2/60 px-3", className)}>
      {icon && <span className="text-accent [&_svg]:size-3.5">{icon}</span>}
      <h2 className="label-caps !text-text">{title}</h2>
      {meta && <span className="text-[11px] text-muted">{meta}</span>}
      <div className="ml-auto flex items-center gap-1.5">{actions}</div>
    </header>
  );
}

export function PanelBody({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn("min-h-0 flex-1 overflow-auto", className)}>{children}</div>;
}

export function Stat({ label, value, sub, tone }: {
  label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: "ok" | "warn" | "risk" | "info";
}) {
  const color = { ok: "text-ok", warn: "text-warn", risk: "text-risk", info: "text-info" }[tone ?? "info"];
  return (
    <div className="flex min-w-0 flex-col gap-0.5 border-l-2 border-line-strong px-3 py-1.5">
      <span className="label-caps truncate">{label}</span>
      <span className={cn("num text-[19px] font-semibold leading-tight", tone ? color : "text-text-strong")}>{value}</span>
      {sub && <span className="truncate text-[10.5px] text-muted">{sub}</span>}
    </div>
  );
}
