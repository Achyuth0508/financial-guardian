"use client";
import { ChevronDown, LogOut, ShieldHalf, UserCircle2 } from "lucide-react";
import { useEffect } from "react";
import { Dot, Tag } from "@/components/fg/badges";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useApi } from "@/lib/client-api";
import { humanize } from "@/lib/format";
import { useMe } from "./session";

type Ready = { status: "operational" | "degraded"; environment: string; workspace: string;
  dependencies: { name: string; ok: boolean; detail: string }[] };

export function Header() {
  const me = useMe();
  const { data, error, reload } = useApi<Ready>("health/ready");
  useEffect(() => {
    const t = setInterval(reload, 30_000); // real readiness check every 30s
    return () => clearInterval(t);
  }, [reload]);

  const tone = error ? "risk" : data?.status === "operational" ? "ok" : data ? "warn" : "muted";
  const statusText = error ? "API unreachable" : data ? (data.status === "operational" ? "All systems operational" : "Degraded") : "Checking…";

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  return (
    <header className="flex h-11 shrink-0 items-center gap-4 border-b border-line bg-panel px-4">
      <div className="flex w-[196px] shrink-0 items-center gap-2">
        <ShieldHalf className="size-5 text-accent" />
        <div className="leading-tight">
          <div className="whitespace-nowrap text-[12.5px] font-semibold tracking-wide text-text-strong">FINANCIAL GUARDIAN</div>
          <div className="whitespace-nowrap text-[9px] uppercase tracking-[0.12em] text-faint">Compliance Intelligence</div>
        </div>
      </div>

      <div className="h-6 w-px bg-line" />
      <div className="flex items-center gap-2 text-[12px]">
        <span className="text-muted">Workspace</span>
        <span className="text-text">{data?.workspace ?? "—"}</span>
      </div>
      {data && <Tag tone={data.environment === "production" ? "risk" : "info"} className="uppercase tracking-wider">{data.environment}</Tag>}

      <div className="ml-auto flex items-center gap-4">
        <div className="flex items-center gap-2 text-[11.5px]"
          title={data?.dependencies.map((d) => `${d.name}: ${d.ok ? "ok" : "FAIL"} (${d.detail})`).join("\n")}>
          <Dot tone={tone} />
          <span className={tone === "ok" ? "text-text" : "text-warn"}>{statusText}</span>
        </div>
        <div className="h-6 w-px bg-line" />
        <DropdownMenu>
          <DropdownMenuTrigger className="flex items-center gap-2 rounded-[2px] px-1.5 py-1 hover:bg-panel-3/60 focus-visible:outline-1">
            <UserCircle2 className="size-5 text-muted" />
            <div className="text-left leading-tight">
              <div className="text-[12px] text-text">{me.full_name}</div>
              <div className="text-[10px] text-muted">{humanize(me.role)}</div>
            </div>
            <ChevronDown className="size-3 text-faint" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-60">
            <DropdownMenuLabel className="text-[11px]">
              <div className="text-text">{me.email}</div>
              <div className="mt-1 text-muted">Role: {humanize(me.role)}</div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="label-caps">Permissions</DropdownMenuLabel>
            <div className="flex flex-wrap gap-1 px-2 pb-2">
              {me.permissions.map((p) => <Tag key={p} className="font-mono">{p}</Tag>)}
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={logout}><LogOut className="size-3.5" /> Sign out</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
