import { getReadiness, type Readiness } from "@/lib/api";

export const dynamic = "force-dynamic";

// Phase 1 page: proves the browser → Next.js → FastAPI → Postgres/Qdrant/MLflow
// path works. Every value shown comes from a live readiness check.
export default async function SystemStatusPage() {
  let data: Readiness | null = null;
  let error: string | null = null;
  try {
    data = await getReadiness();
  } catch (e) {
    error = e instanceof Error ? e.message : "Unknown error";
  }

  return (
    <main className="mx-auto max-w-3xl p-8">
      <header className="mb-6 flex items-baseline justify-between border-b border-border pb-3">
        <h1 className="text-base font-semibold tracking-wide">FINANCIAL GUARDIAN · System Status</h1>
        {data && (
          <span className="text-muted">
            {data.workspace} · <span className="uppercase">{data.environment}</span>
          </span>
        )}
      </header>

      {error && (
        <div className="border border-risk/60 bg-risk/10 p-4 text-risk">
          API unreachable: {error}
        </div>
      )}

      {data && (
        <section className="border border-border bg-panel">
          <div className="flex items-center justify-between border-b border-border px-4 py-2">
            <span className="text-xs uppercase tracking-wider text-muted">Dependencies</span>
            <span className={data.status === "operational" ? "text-ok" : "text-warn"}>
              ● {data.status.toUpperCase()}
            </span>
          </div>
          <table className="w-full">
            <tbody>
              {data.dependencies.map((d) => (
                <tr key={d.name} className="border-b border-border/60 last:border-0">
                  <td className="px-4 py-2 font-medium">{d.name}</td>
                  <td className={`px-4 py-2 ${d.ok ? "text-ok" : "text-risk"}`}>{d.ok ? "OK" : "FAIL"}</td>
                  <td className="px-4 py-2 text-muted">{d.detail}</td>
                  <td className="px-4 py-2 text-right tabular-nums text-muted">
                    {d.latency_ms !== null ? `${d.latency_ms} ms` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  );
}
