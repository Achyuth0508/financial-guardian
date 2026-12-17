"use client";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { apiGet, apiSend } from "@/lib/client-api";
import type { AgentRunDetail, AgentRunSummary } from "@/lib/types";

const ACTIVE = new Set(["queued", "running"]);

/** Runs for a case plus the detail of the selected (default: latest) run. Polls while a run is active. */
export function useAgentRuns(caseRef: string | null) {
  const [runs, setRuns] = useState<AgentRunSummary[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<AgentRunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    if (!caseRef) return;
    try {
      const rs = await apiGet<AgentRunSummary[]>(`investigations/${caseRef}/agent-runs`);
      setRuns(rs);
      const id = selected ?? rs[0]?.id ?? null;
      setDetail(id ? await apiGet<AgentRunDetail>(`agent/runs/${id}`) : null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [caseRef, selected]);

  useEffect(() => {
    setRuns(null);
    setDetail(null);
    setSelected(null);
  }, [caseRef]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!detail || !ACTIVE.has(detail.status)) return;
    const t = setTimeout(() => void load(), 2000);
    return () => clearTimeout(t);
  }, [detail, load]);

  async function start() {
    if (!caseRef) return;
    setStarting(true);
    try {
      const r = await apiSend<AgentRunSummary>("POST", `investigations/${caseRef}/agent-runs`);
      toast.success("AI investigation started", { description: "Each step appears in the trace as it runs." });
      setSelected(r.id);
      await load();
    } catch (e) {
      toast.error("Could not start", { description: e instanceof Error ? e.message : String(e) });
    } finally {
      setStarting(false);
    }
  }

  return { runs, detail, error, starting, start, reload: load, select: setSelected, active: !!detail && ACTIVE.has(detail.status) };
}
