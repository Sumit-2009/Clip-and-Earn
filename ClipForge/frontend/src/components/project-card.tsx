"use client";
import Link from "next/link";
import { MonitorPlay, HardDrive, Radio, Gamepad2, Film } from "lucide-react";
import { mediaUrl, type Project } from "@/lib/api";
import { fmtAgo, fmtDuration } from "@/lib/format";
import { Progress, StatusBadge } from "./ui";

export function SourceIcon({ type, className = "h-3.5 w-3.5" }: { type: string; className?: string }) {
  if (type === "youtube") return <MonitorPlay className={className} />;
  if (type === "livestream") return <Radio className={className} />;
  return <HardDrive className={className} />;
}

export function ProjectCard({ p }: { p: Project }) {
  const job = p.job;
  const processing = p.status === "processing" && job;
  return (
    <Link
      href={`/projects/${p.id}`}
      className="group block overflow-hidden rounded-[var(--radius-card)] border border-ink-800 bg-ink-900 transition-colors hover:border-ink-700"
    >
      <div className="relative aspect-video bg-ink-875">
        {p.has_thumb ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={mediaUrl(`/projects/${p.id}/media/thumb`, p.updated_at)} alt="" className="h-full w-full object-cover opacity-90 transition-opacity group-hover:opacity-100" />
        ) : (
          <div className="flex h-full items-center justify-center text-ink-600"><Film className="h-7 w-7" /></div>
        )}
        <div className="absolute left-2 top-2 flex gap-1.5">
          <StatusBadge status={processing ? job!.status : p.status} />
          {p.settings?.gaming_mode && (
            <span className="inline-flex items-center gap-1 rounded-md bg-black/60 px-1.5 py-0.5 text-[11px] text-ink-100"><Gamepad2 className="h-3 w-3" />Gaming</span>
          )}
        </div>
        {p.duration ? (
          <span className="num absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 text-[11px]">{fmtDuration(p.duration)}</span>
        ) : null}
      </div>
      <div className="p-3.5">
        <div className="truncate text-[14px] font-medium">{p.name}</div>
        <div className="mt-1 flex items-center gap-2 text-[12px] text-ink-400">
          <SourceIcon type={p.source_type} />
          <span>{p.clip_count} clips</span>
          {p.selected_count > 0 && <span>· {p.selected_count} selected</span>}
          <span className="ml-auto">{fmtAgo(p.created_at)}</span>
        </div>
        {processing && (
          <div className="mt-3">
            <Progress value={job!.progress} />
            <div className="mt-1.5 truncate text-[11.5px] text-ink-500">{job!.operation}</div>
          </div>
        )}
      </div>
    </Link>
  );
}
