// Server-side API access. API_INTERNAL_URL is the address of the FastAPI
// service as seen from the Next.js server (http://api:8000 inside compose).
const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export type DependencyStatus = { name: string; ok: boolean; detail: string; latency_ms: number | null };
export type Readiness = {
  status: "operational" | "degraded";
  environment: string;
  workspace: string;
  dependencies: DependencyStatus[];
};

export async function getReadiness(): Promise<Readiness> {
  const res = await fetch(`${API_URL}/api/v1/health/ready`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API returned HTTP ${res.status}`);
  return res.json();
}
