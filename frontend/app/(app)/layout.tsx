import { redirect } from "next/navigation";
import { Header } from "@/components/shell/header";
import { SessionProvider } from "@/components/shell/session";
import { Sidebar } from "@/components/shell/sidebar";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { serverFetch } from "@/lib/server-api";
import type { Me } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const me = await serverFetch<Me>("/auth/me");
  if (!me.ok) redirect("/login");
  return (
    <SessionProvider me={me.data}>
      <TooltipProvider delayDuration={150}>
      <div className="flex h-screen flex-col">
        <Header />
        <div className="flex min-h-0 flex-1">
          <Sidebar />
          <main className="min-w-0 flex-1 overflow-auto">{children}</main>
        </div>
      </div>
      </TooltipProvider>
      <Toaster position="bottom-right" theme="dark" richColors closeButton />
    </SessionProvider>
  );
}
