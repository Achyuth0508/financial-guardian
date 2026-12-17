"use client";
import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Tag } from "@/components/fg/badges";
import { apiGet, apiSend } from "@/lib/client-api";
import type { Job } from "@/lib/types";

/** Start a background job and poll GET /jobs/{id} until it finishes. */
export function useJob(onFinished?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  useEffect(() => {
    if (!job || job.status === "succeeded" || job.status === "failed") return;
    const t = setTimeout(async () => {
      try {
        const next = await apiGet<Job>(`jobs/${job.id}`);
        setJob(next);
        if (next.status === "succeeded") { toast.success(`${next.job_type} finished`); onFinished?.(next); }
        if (next.status === "failed") toast.error(`${next.job_type} failed`, { description: next.error?.split("\n")[0] });
      } catch (e) {
        toast.error("Could not read job status", { description: String(e) });
      }
    }, 1500);
    return () => clearTimeout(t);
  }, [job, onFinished]);

  async function start(path: string) {
    try {
      const { job_id } = await apiSend<{ job_id: string }>("POST", path);
      setJob({ id: job_id, job_type: path, status: "queued", attempts: 0, result: null, error: null,
        created_at: new Date().toISOString(), started_at: null, finished_at: null });
    } catch (e) {
      toast.error("Could not start job", { description: e instanceof Error ? e.message : String(e) });
    }
  }
  return { job, start, running: !!job && (job.status === "queued" || job.status === "running") };
}

export function JobStatus({ job }: { job: Job | null }) {
  if (!job) return null;
  const tone = job.status === "succeeded" ? "ok" : job.status === "failed" ? "risk" : "info";
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px]">
      {(job.status === "queued" || job.status === "running") && <Loader2 className="size-3 animate-spin text-info" />}
      <Tag tone={tone}>{job.status}</Tag>
      <span className="font-mono text-faint">{job.id.slice(0, 8)}</span>
    </span>
  );
}
