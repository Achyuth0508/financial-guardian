"use client";
import { Loader2, ShieldHalf } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const DEMO_ACCOUNTS = [
  ["analyst", "Compliance Analyst"], ["senior", "Senior Reviewer"], ["auditor", "Auditor"], ["admin", "Administrator"],
];

function LoginForm() {
  const params = useSearchParams();
  const [email, setEmail] = useState("analyst@demo.financial-guardian.example");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const res = await fetch("/api/auth/login", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }),
    });
    if (res.ok) {
      const next = params.get("next");
      window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/command-center";
    } else {
      setError((await res.json().catch(() => ({}))).detail ?? "Login failed");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="w-[360px] border border-line bg-panel">
      <div className="flex items-center gap-2 border-b border-line bg-panel-2/60 px-5 py-4">
        <ShieldHalf className="size-6 text-accent" />
        <div>
          <div className="text-[14px] font-semibold tracking-wide text-text-strong">FINANCIAL GUARDIAN</div>
          <div className="text-[10px] uppercase tracking-[0.14em] text-faint">Compliance Intelligence · Reviewer Sign-in</div>
        </div>
      </div>
      <div className="flex flex-col gap-3 p-5">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="email" className="label-caps">Email</Label>
          <Input id="email" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="password" className="label-caps">Password</Label>
          <Input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
        {error && <div className="border-l-2 border-risk bg-risk/5 px-2 py-1.5 text-risk" role="alert">{error}</div>}
        <button disabled={busy} className="flex h-8 items-center justify-center gap-2 bg-info font-medium text-white hover:bg-info/90 disabled:opacity-60">
          {busy && <Loader2 className="size-3.5 animate-spin" />} Sign in
        </button>
        <div className="border-t border-line pt-3 text-[11px] text-muted">
          <div className="mb-1.5">Synthetic demo accounts (password: <code>DEMO_USER_PASSWORD</code> in <code>.env</code>):</div>
          <div className="grid grid-cols-2 gap-1">
            {DEMO_ACCOUNTS.map(([local, role]) => (
              <button type="button" key={local} onClick={() => setEmail(`${local}@demo.financial-guardian.example`)}
                className="border border-line px-2 py-1 text-left hover:border-line-strong hover:text-text">{role}</button>
            ))}
          </div>
        </div>
      </div>
    </form>
  );
}

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-bg">
      <Suspense><LoginForm /></Suspense>
    </main>
  );
}
