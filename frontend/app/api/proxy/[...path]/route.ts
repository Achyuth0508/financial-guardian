/**
 * Same-origin proxy from the browser to FastAPI.
 *
 * The JWT lives only in an httpOnly cookie on this origin. This handler reads
 * it and forwards the request with an Authorization header, so client-side
 * JavaScript never sees the token. State-changing requests must carry an
 * Origin header matching this host (CSRF defence in addition to SameSite=Strict).
 */
import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { API_URL, SESSION_COOKIE } from "@/lib/config";

const ALLOWED_PREFIXES = [
  "investigations", "transactions", "escalations", "metrics", "rules", "models", "monitoring",
  "jobs", "audit", "health", "auth/me", "reviewer-actions", "documents", "policies", "agent", "reporting", "admin",
];

async function forward(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const joined = path.join("/");
  if (!ALLOWED_PREFIXES.some((p) => joined === p || joined.startsWith(`${p}/`))) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  if (req.method !== "GET") {
    const origin = req.headers.get("origin");
    const host = req.headers.get("host");
    if (!origin || new URL(origin).host !== host) {
      return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
    }
  }
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });

  const url = new URL(req.url);
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  const ct = req.headers.get("content-type");
  if (ct) headers["Content-Type"] = ct;
  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/api/v1/${joined}${url.search}`, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer(),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ detail: "API unreachable" }, { status: 503 });
  }
  const outHeaders = new Headers();
  for (const h of ["content-type", "content-disposition", "x-content-type-options", "content-security-policy"]) {
    const v = upstream.headers.get(h);
    if (v) outHeaders.set(h, v);
  }
  return new NextResponse(upstream.body, { status: upstream.status, headers: outHeaders });
}

export { forward as GET, forward as POST, forward as PATCH, forward as DELETE };
