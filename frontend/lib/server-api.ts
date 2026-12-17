import "server-only";
import { cookies } from "next/headers";
import { API_URL, SESSION_COOKIE } from "./config";

/** Fetch the FastAPI backend from a server component, authenticated with the session cookie. */
export async function serverFetch<T>(path: string): Promise<{ ok: true; data: T } | { ok: false; status: number }> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return { ok: false, status: 401 };
  try {
    const res = await fetch(`${API_URL}/api/v1${path}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!res.ok) return { ok: false, status: res.status };
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, status: 503 };
  }
}
