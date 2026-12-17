import { NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/config";

export async function POST() {
  const out = NextResponse.json({ ok: true });
  out.cookies.delete(SESSION_COOKIE);
  return out;
}
