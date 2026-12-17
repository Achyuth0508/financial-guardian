"use client";
import {
  BarChart3, Database, FileSearch, Gauge, Lock, ListChecks, Scale, Settings, ShieldAlert, ShieldCheck,
  Timer, UserCheck, Radar,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Dot } from "@/components/fg/badges";
import { useApi } from "@/lib/client-api";
import type { Boundary } from "@/lib/types";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/command-center", label: "Command Center", icon: Gauge },
  { href: "/review-queue", label: "Review Queue", icon: ListChecks },
  { href: "/intelligence", label: "Intelligence", icon: Radar },
  { href: "/evidence-center", label: "Evidence Center", icon: FileSearch },
  { href: "/policies", label: "Policies & Controls", icon: Scale },
  { href: "/human-oversight", label: "Human Oversight", icon: UserCheck },
  { href: "/escalations", label: "Escalations", icon: ShieldAlert },
  { href: "/reporting-audit", label: "Reporting & Audit", icon: BarChart3 },
  { href: "/admin", label: "Admin", icon: Settings },
];

const BOUNDARY_ITEMS: { key: keyof Boundary; label: string; icon: typeof Lock }[] = [
  { key: "data_boundary", label: "Data boundary", icon: Database },
  { key: "ai_processing", label: "AI processing", icon: ShieldCheck },
  { key: "retention", label: "Data retention", icon: Timer },
  { key: "access_control", label: "Access control", icon: Lock },
];

export function Sidebar() {
  const pathname = usePathname();
  const { data, error } = useApi<Boundary>("health/boundary");
  return (
    <aside className="flex w-[212px] shrink-0 flex-col border-r border-line bg-panel">
      <nav className="flex flex-col gap-px py-2" aria-label="Main">
        {NAV.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`) ||
            (href === "/review-queue" && pathname.startsWith("/investigations"));
          return (
            <Link key={href} href={href}
              className={cn(
                "relative flex h-8 items-center gap-2.5 px-4 text-[12.5px] text-muted transition-colors hover:bg-panel-3/50 hover:text-text",
                active && "bg-info/10 text-text-strong before:absolute before:inset-y-0 before:left-0 before:w-[2px] before:bg-accent",
              )}>
              <Icon className={cn("size-[15px]", active ? "text-accent" : "text-faint")} />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="mt-auto border-t border-line px-3 py-3">
        <div className="label-caps mb-2 px-1">Data Boundary Controls</div>
        {error && <div className="px-1 text-[11px] text-risk">Status unavailable</div>}
        <ul className="flex flex-col gap-1">
          {BOUNDARY_ITEMS.map(({ key, label, icon: Icon }) => {
            const item = data?.[key];
            return (
              <li key={key} title={item?.detail} className="flex items-start gap-2 rounded-[2px] border border-line bg-panel-2/50 px-2 py-1.5">
                <Icon className="mt-0.5 size-3 shrink-0 text-faint" />
                <div className="min-w-0 flex-1">
                  <div className="text-[10.5px] text-muted">{label}</div>
                  <div className="truncate text-[11.5px] text-text">{item ? item.label : "…"}</div>
                </div>
                {item && <span className="mt-1"><Dot tone={item.status === "ok" ? "ok" : "warn"} /></span>}
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}
