"use client";
import clsx from "clsx";
import Link from "next/link";
import { useState } from "react";
import { ChevronDown, RotateCcw, Square, Trash2, Download, Check, Circle } from "lucide-react";
import { api, mediaUrl, isActive, type Job } from "@/lib/api";
import { fmtAgo, fmtDuration, PIPELINE_STAGES, STATUS_LABEL } from "@/lib/format";
import { useApi, useNow } from "@/lib/hooks";
import { Button, Progress, StatusBadge, Spinner, ErrorNote } from "./ui";
import { useFeedback } from "./feedback";

export function JobLog({ jobId, active }: { jobId: string; active: boolean }) {
  const { data } = useApi<Job>(`/jobs/${jobId}`, active ? 1500 : undefined);
  if (!data) return <div className="py-3"><Spinner /></div>;
  return (
    <div className="space-y-3">
      {data.error && <ErrorNote>{data.error.split("\n\n")[0]}</ErrorNote>}
      <pre className="max-h-72 overflow-auto rounded-lg border border-ink-800 bg-ink-950 p-3 text-[11.5px] leading-relaxed text-ink-300 whitespace-pre-wrap break-all">
        {data.log?.trim() || "No log output yet."}
      </pre>
      {data.error && data.error.includes("\n\n") && (
        <details className="text-[12px] text-ink-400">
          <summary className="cursor-pointer">Technical details</summary>
          <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-ink-950 p-3 text-[11px] whitespace-pre-wrap">{data.error}</pre>
        </details>
      )}
    </div>
  );
}

export function JobActions({ job, onChange }: { job: Job; onChange?: () => void }) {
  const { toast } = useFeedback();
  const [busy, setBusy] = useState(false);
  const act = async (fn: () => Promise<unknown>, msg: string) => {
    setBusy(true);
    try {
      await fn();
      toast(msg, "info");
      onChange?.();
    } catch (e) {
      toast((e as Error).message, "bad");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="flex items-center gap-1.5">
      {isActive(job.status) && (
        <Button size="sm" variant="ghost" loading={busy} icon={<Square className="h-3 w-3" />}
          onClick={() => act(() => api.post(`/jobs/${job.id}/cancel`), "Cancelling job")}>
          Cancel
        </Button>
      )}
      {(job.status === "failed" || job.status === "cancelled") && (
        <Button size="sm" loading={busy} icon={<RotateCcw className="h-3 w-3" />}
          onClick={() => act(() => api.post(`/jobs/${job.id}/retry`), "Job re-queued")}>
          Retry
        </Button>
      )}
      {job.status === "completed" && job.kind === "zip" && (
        <a href={mediaUrl(`/jobs/${job.id}/file`)} download>
          <Button size="sm" variant="primary" icon={<Download className="h-3 w-3" />}>Download ZIP</Button>
        </a>
      )}
      {!isActive(job.status) && (
        <Button size="icon" variant="ghost" title="Remove from list"
          onClick={() => act(() => api.del(`/jobs/${job.id}`), "Removed")}>
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      )}
    </div>
  );
}

export function JobRow({ job, onChange, showProjectLink = true }: { job: Job; onChange?: () => void; showProjectLink?: boolean }) {
  const [open, setOpen] = useState(job.status === "failed");
  const active = isActive(job.status);
  const now = useNow(active);
  const elapsed = job.started_at ? (job.finished_at ?? now) - job.started_at : null;
  return (
    <div className="rounded-lg border border-ink-800 bg-ink-900">
      <div className="flex items-center gap-4 px-4 py-3">
        <button onClick={() => setOpen(!open)} className="text-ink-500 hover:text-ink-200 cursor-pointer" aria-label="Toggle details">
          <ChevronDown className={clsx("h-4 w-4 transition-transform", open && "rotate-180")} />
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate text-[13.5px] font-medium">{job.name}</span>
            <StatusBadge status={job.status} />
          </div>
          <div className="mt-1.5 flex items-center gap-3">
            <Progress value={job.progress} className="max-w-md" tone={job.status === "failed" ? "bad" : job.status === "completed" ? "ok" : "ember"} indeterminate={active && job.progress < 0.005 && job.status !== "queued"} />
            <span className="num w-11 text-right text-[12px] text-ink-400">{Math.round(job.progress * 100)}%</span>
          </div>
          <div className="mt-1 truncate text-[12px] text-ink-400">
            {job.operation}
            {active && job.eta != null && job.eta > 5 && <span className="text-ink-500"> · about {fmtDuration(job.eta)} left</span>}
          </div>
        </div>
        <div className="hidden md:block w-32 text-right text-[11.5px] text-ink-500 leading-relaxed">
          <div>{fmtAgo(job.created_at)}</div>
          {elapsed != null && <div className="num">{fmtDuration(elapsed)}</div>}
        </div>
        {showProjectLink && job.project_id && (
          <Link href={job.clip_id ? `/projects/${job.project_id}/clips/${job.clip_id}` : `/projects/${job.project_id}`} className="hidden lg:block text-[12px] text-ink-400 hover:text-ember-400">
            Open
          </Link>
        )}
        <JobActions job={job} onChange={onChange} />
      </div>
      {open && (
        <div className="border-t border-ink-800 px-4 py-3">
          <JobLog jobId={job.id} active={active} />
        </div>
      )}
    </div>
  );
}

/** Stage checklist for project processing jobs. */
export function PipelineStages({ job }: { job: Job }) {
  const idx = PIPELINE_STAGES.indexOf(job.status as (typeof PIPELINE_STAGES)[number]);
  const done = job.status === "completed";
  return (
    <ol className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3 lg:grid-cols-6">
      {PIPELINE_STAGES.map((s, i) => {
        const state = done || (idx >= 0 && i < idx) ? "done" : i === idx ? "active" : "todo";
        return (
          <li key={s} className="flex items-center gap-2 text-[12.5px]">
            {state === "done" ? (
              <Check className="h-3.5 w-3.5 text-ok" />
            ) : state === "active" ? (
              <Spinner className="h-3.5 w-3.5 text-ember-500" />
            ) : (
              <Circle className="h-3 w-3 text-ink-600" />
            )}
            <span className={clsx(state === "active" ? "text-ink-50" : state === "done" ? "text-ink-300" : "text-ink-500")}>
              {STATUS_LABEL[s]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
