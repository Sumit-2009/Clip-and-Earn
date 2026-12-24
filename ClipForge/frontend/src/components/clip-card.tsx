"use client";
import clsx from "clsx";
import Link from "next/link";
import { useRef, useState } from "react";
import { Check, X, Pencil, Play, Copy, ChevronDown, Download, Sparkles, Loader2 } from "lucide-react";
import { api, mediaUrl, type Clip } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { copyText } from "@/lib/hooks";
import { Badge, Button, ScoreRing } from "./ui";
import { useFeedback } from "./feedback";

const DIM_SHORT: Record<string, string> = {
  hook: "Hook", context: "Context", emotion: "Emotion", info: "Info", story: "Story", clarity: "Audio",
  visual: "Visual", engagement: "Engage", ending: "Ending", standalone: "Standalone",
};

export function metadataText(c: Clip) {
  const s = c.social;
  return [
    `Title: ${s.title}`, `Hook: ${s.hook}`, `Shorts title: ${s.shorts_title}`, `Description: ${s.description}`,
    `Hashtags: ${s.hashtags.join(" ")}`, `Caption: ${s.caption}`,
  ].join("\n");
}

/** 9:16 rendered preview of the final composition; plays muted on hover. */
function VerticalMedia({ clip, onPreview, rendering }: { clip: Clip; onPreview: (c: Clip) => void; rendering?: boolean }) {
  const ref = useRef<HTMLVideoElement>(null);
  const aspect = clip.preview_aspect === "1:1" ? "aspect-square" : clip.preview_aspect === "16:9" ? "aspect-video" : "aspect-[9/16]";
  return (
    <button
      onClick={() => onPreview(clip)}
      onMouseEnter={() => ref.current?.play().catch(() => {})}
      onMouseLeave={() => { if (ref.current) { ref.current.pause(); ref.current.currentTime = 0.5; } }}
      className={clsx("relative w-[132px] shrink-0 self-start overflow-hidden bg-black cursor-pointer", aspect)}
      aria-label="Preview the vertical clip"
      title="Play the vertical preview"
    >
      {clip.has_preview ? (
        <video ref={ref} src={mediaUrl(`/clips/${clip.id}/media/preview`, clip.preview_mtime) + "#t=0.5"} muted loop playsInline preload="metadata"
          className="h-full w-full object-cover" />
      ) : clip.has_thumb ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={mediaUrl(`/clips/${clip.id}/media/thumb`, clip.updated_at)} alt="" className="h-full w-full object-cover opacity-45 blur-[1px]" />
      ) : null}
      {!clip.has_preview && (
        <span className="absolute inset-x-1.5 bottom-1.5 flex items-center justify-center gap-1 rounded bg-black/75 px-1 py-1 text-[10.5px] text-ink-200">
          {rendering ? <><Loader2 className="h-3 w-3 animate-spin" />Rendering 9:16</> : "No preview yet"}
        </span>
      )}
      {clip.has_preview && clip.preview_stale && (
        <span className="absolute left-1.5 top-1.5 rounded bg-warn/90 px-1 py-0.5 text-[10px] font-semibold text-ink-950">outdated</span>
      )}
      <span className="absolute right-1.5 top-1.5 rounded-full bg-black/60 p-1 opacity-0 transition group-hover:opacity-100"><Play className="h-3 w-3 fill-current" /></span>
    </button>
  );
}

export function ClipCard({
  clip,
  onChange,
  onPreview,
  checked,
  onCheck,
  rendering,
}: {
  clip: Clip;
  onChange: (c: Partial<Clip> & { id: string }) => void;
  onPreview: (c: Clip) => void;
  checked: boolean;
  onCheck: (v: boolean) => void;
  rendering?: boolean;
}) {
  const { toast } = useFeedback();
  const [open, setOpen] = useState(false);
  const setStatus = async (status: Clip["status"]) => {
    onChange({ id: clip.id, status });
    try {
      await api.patch(`/clips/${clip.id}`, { status });
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  };
  const dims = Object.entries(clip.scores).filter(([k, v]) => typeof v === "number" && DIM_SHORT[k]) as [string, number][];
  const lastExport = clip.exports.find((e) => e.exists);
  return (
    <div
      className={clsx(
        "group flex overflow-hidden rounded-[var(--radius-card)] border bg-ink-900 transition-colors",
        clip.status === "selected" ? "border-ok/40" : clip.status === "rejected" ? "border-ink-850 opacity-55" : "border-ink-800 hover:border-ink-700",
      )}
    >
      <VerticalMedia clip={clip} onPreview={onPreview} rendering={rendering} />
      <div className="relative flex min-w-0 flex-1 flex-col p-3.5">
        <label className="absolute right-2.5 top-2.5 flex h-6 w-6 cursor-pointer items-center justify-center rounded-md bg-ink-850" title="Check for bulk actions">
          <input type="checkbox" className="h-3.5 w-3.5 accent-ember-500 cursor-pointer" checked={checked} onChange={(e) => onCheck(e.target.checked)} />
        </label>
        <div className="mb-2 flex flex-wrap items-center gap-1.5 pr-8">
          {clip.status === "selected" && <span className="rounded-md bg-ok px-1.5 py-0.5 text-[11px] font-semibold text-ink-950">Selected</span>}
          {lastExport && <span className="inline-flex items-center gap-1 rounded-md bg-ok/12 px-1.5 py-0.5 text-[11px] text-ok"><Download className="h-3 w-3" />Exported</span>}
          <span className="num rounded-md bg-ink-800 px-1.5 py-0.5 text-[11px] text-ink-300">{Math.round(clip.duration)}s</span>
        </div>
        <div className="flex items-start gap-3">
          {clip.origin === "auto" ? <ScoreRing score={clip.score} /> : <Badge>Manual</Badge>}
          <div className="min-w-0 flex-1">
            <div className="line-clamp-2 text-[14px] font-medium leading-snug">{clip.title}</div>
            <div className="num mt-1 text-[12px] text-ink-500">
              {fmtTime(clip.start)} – {fmtTime(clip.end)}
            </div>
          </div>
        </div>
        {clip.tags.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1">
            {clip.tags.slice(0, 5).map((t) => <Badge key={t} tone={t === "manual" ? "neutral" : "ember"}>{t}</Badge>)}
          </div>
        )}
        <p className={clsx("mt-2.5 text-[12.5px] leading-relaxed text-ink-400", !open && "line-clamp-2")}>
          <Sparkles className="mr-1 inline h-3 w-3 text-ember-500" />
          {clip.reason}
        </p>
        {open && (
          <div className="mt-3 space-y-3 animate-in">
            {dims.length > 0 && (
              <div className="grid grid-cols-5 gap-x-2 gap-y-1.5">
                {dims.map(([k, v]) => (
                  <div key={k} title={`${DIM_SHORT[k]}: ${v}/100`}>
                    <div className="text-[10.5px] text-ink-500">{DIM_SHORT[k]}</div>
                    <div className="mt-0.5 h-1 rounded-full bg-ink-800"><div className="h-1 rounded-full bg-ink-400" style={{ width: `${v}%` }} /></div>
                  </div>
                ))}
              </div>
            )}
            <div className="rounded-lg bg-ink-925 p-2.5 text-[12.5px] leading-relaxed text-ink-300 max-h-36 overflow-y-auto">
              {clip.transcript || <span className="text-ink-500">No speech in this segment.</span>}
            </div>
            <div className="space-y-1.5 text-[12.5px]">
              <div><span className="text-ink-500">Hook · </span>{clip.social.hook}</div>
              <div><span className="text-ink-500">Shorts title · </span>{clip.social.shorts_title}</div>
              <div className="text-ink-400">{clip.social.hashtags.join(" ")}</div>
            </div>
            <Button size="sm" variant="ghost" icon={<Copy className="h-3 w-3" />}
              onClick={async () => { await copyText(metadataText(clip)); toast("Metadata copied"); }}>
              Copy metadata
            </Button>
          </div>
        )}
        <div className="mt-auto pt-3">
          <div className="flex items-center gap-1.5">
            <Button size="sm" variant={clip.status === "selected" ? "primary" : "secondary"} icon={<Check className="h-3.5 w-3.5" />}
              onClick={() => setStatus(clip.status === "selected" ? "suggested" : "selected")}>
              {clip.status === "selected" ? "Selected" : "Select"}
            </Button>
            <Button size="icon" variant="ghost" title={clip.status === "rejected" ? "Restore" : "Reject"}
              onClick={() => setStatus(clip.status === "rejected" ? "suggested" : "rejected")}>
              <X className="h-4 w-4" />
            </Button>
            <Button size="icon" variant="ghost" title="More details" onClick={() => setOpen(!open)}>
              <ChevronDown className={clsx("h-4 w-4 transition-transform", open && "rotate-180")} />
            </Button>
            <Link href={`/projects/${clip.project_id}/clips/${clip.id}`} className="ml-auto">
              <Button size="sm" icon={<Pencil className="h-3 w-3" />}>Edit</Button>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
