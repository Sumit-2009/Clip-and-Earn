"use client";
import clsx from "clsx";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { FolderOpen, Square, Trash2, Radio, Copy, Film, CheckCircle2, AlertTriangle, Loader2 } from "lucide-react";
import { Page } from "@/components/shell";
import { Badge, Button, Card, EmptyState, Modal, PageHeader } from "@/components/ui";
import { AutopilotStart } from "@/components/autopilot-start";
import { ModeCompare } from "@/components/mode-compare";
import { api, mediaUrl, autopilotFile, type AutopilotClip, type AutopilotRun } from "@/lib/api";
import { useApi, copyText } from "@/lib/hooks";
import { fmtAgo, fmtDuration } from "@/lib/format";
import { useFeedback } from "@/components/feedback";

function StatusPill({ run }: { run: AutopilotRun }) {
  if (run.status === "running" && run.live && !run.stream_ended)
    return <Badge tone="bad"><Radio className="mr-1 h-3 w-3 animate-pulse" />Clipping live</Badge>;
  if (run.status === "running") return <Badge tone="ember"><Loader2 className="mr-1 h-3 w-3 animate-spin" />Working</Badge>;
  if (run.status === "completed") return <Badge tone="ok"><CheckCircle2 className="mr-1 h-3 w-3" />Done</Badge>;
  if (run.status === "stopped") return <Badge>Stopped</Badge>;
  return <Badge tone="bad"><AlertTriangle className="mr-1 h-3 w-3" />Failed</Badge>;
}

function RunRow({ run, active, onSelect }: { run: AutopilotRun; active: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={clsx(
        "w-full rounded-xl border p-3.5 text-left transition-colors cursor-pointer",
        active ? "border-ember-500/50 bg-ember-500/[0.05]" : "border-ink-800 bg-ink-900 hover:border-ink-700",
      )}
    >
      <div className="flex items-center gap-2">
        <StatusPill run={run} />
        <span className="num ml-auto text-[12px] text-ink-400">{run.clip_count} clips</span>
      </div>
      <div className="mt-2 line-clamp-2 text-[13.5px] font-medium">{run.title}</div>
      <div className="mt-1 truncate text-[12px] text-ink-500">{run.status === "running" ? run.phase : `Started ${fmtAgo(run.started_at)}`}</div>
    </button>
  );
}

function ClipTile({ run, clip, onOpen }: { run: AutopilotRun; clip: AutopilotClip; onOpen: () => void }) {
  return (
    <button type="button" onClick={onOpen} className="group text-left cursor-pointer">
      <div className="relative aspect-[9/16] overflow-hidden rounded-lg border border-ink-800 bg-ink-925">
        {clip.thumb ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={autopilotFile(run.id, clip.thumb, clip.size)} alt="" loading="lazy"
            className="h-full w-full object-cover transition-transform group-hover:scale-[1.02]" />
        ) : (
          <div className="flex h-full items-center justify-center text-ink-600"><Film className="h-6 w-6" /></div>
        )}
        <span className="num absolute bottom-1.5 right-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[11px]">{fmtDuration(clip.duration)}</span>
        {clip.at && <span className="num absolute left-1.5 top-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[11px]">@ {clip.at}</span>}
      </div>
      <div className="mt-1.5 line-clamp-2 text-[12.5px] leading-snug text-ink-100">{clip.title}</div>
      <div className="text-[11px] text-ink-500">{clip.file}</div>
    </button>
  );
}

function RunDetail({ id, onRemoved, onRetry }: { id: string; onRemoved: () => void; onRetry: (id: string) => void }) {
  const { toast } = useFeedback();
  const { data: run, reload } = useApi<AutopilotRun>(`/autopilot/${id}`, (d) => (d && d.status !== "running" ? 15000 : 4000));
  const [open, setOpen] = useState<AutopilotClip | null>(null);
  if (!run) return <Card className="p-8 text-center text-ink-500">Loading…</Card>;

  const post = (c: AutopilotClip) =>
    `${c.title}\n\n${c.description ?? ""}\n\n${(c.hashtags || []).join(" ")}`.trim();

  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2"><StatusPill run={run} /><span className="text-[12px] text-ink-500">started {fmtAgo(run.started_at)}</span></div>
            <div className="mt-2 text-[16px] font-semibold leading-snug">{run.title}</div>
            <div className="mt-1 truncate text-[12px] text-ink-500">{run.source}</div>
          </div>
          <div className="flex gap-2">
            {run.status === "completed" && run.clip_count > 0 && (
              <a href={mediaUrl('/autopilot/' + run.id + '/archive')}>
                <Button>Download all clips</Button>
              </a>
            )}
            {run.status === "failed" && (
              <Button onClick={async () => {
                try {
                  const next = await api.post<AutopilotRun>("/autopilot", { source: run.source });
                  onRetry(next.id);
                } catch (e) { toast((e as Error).message, "bad"); }
              }}>Retry</Button>
            )}
            {run.folder && (
              <Button icon={<FolderOpen className="h-4 w-4" />} onClick={() => api.post(`/autopilot/${run.id}/reveal`).catch((e) => toast(e.message, "bad"))}>
                Open folder
              </Button>
            )}
            {run.status === "running" ? (
              <Button variant="danger" icon={<Square className="h-3.5 w-3.5" />}
                onClick={async () => { await api.post(`/autopilot/${run.id}/stop`); toast("Stopped. Clips already made are kept."); reload(); }}>
                Stop
              </Button>
            ) : (
              <Button variant="ghost" icon={<Trash2 className="h-4 w-4" />} title="Remove from this list (files stay on disk)"
                onClick={async () => { await api.del(`/autopilot/${run.id}`); onRemoved(); }}>
                Remove
              </Button>
            )}
          </div>
        </div>
        <div className="mt-4 grid gap-3 rounded-lg bg-ink-925 p-3 text-[12.5px] sm:grid-cols-3">
          <div><div className="text-ink-500">Clips ready</div><div className="num text-[18px] font-semibold">{run.clip_count}</div></div>
          <div><div className="text-ink-500">{run.status === "running" ? "Now" : "Result"}</div><div className="line-clamp-2 text-ink-200">{run.status === "failed" ? run.error ?? run.phase : run.phase}</div></div>
          <div><div className="text-ink-500">Saved to</div><div className="break-all text-ink-200">{run.folder ?? "…"}</div></div>
        </div>
        {run.live && run.status === "running" && !run.stream_ended && (
          <p className="mt-3 flex items-center gap-1.5 text-[12px] text-ink-400">
            <Radio className="h-3.5 w-3.5 text-bad" /> The stream is still live: every 15 minutes that airs is clipped right away, and
            the run finishes on its own when the stream ends. Closing this page doesn&apos;t stop it.
          </p>
        )}
      </Card>

      {run.clips && run.clips.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6">
          {run.clips.map((c) => <ClipTile key={c.file} run={run} clip={c} onOpen={() => setOpen(c)} />)}
        </div>
      ) : (
        <EmptyState icon={<Film className="h-6 w-6" />} title={run.status === "running" ? "Working on the first clips…" : "No clips"}>
          {run.status === "running" ? "Downloading and analyzing. The first clips usually appear within a few minutes." : run.error}
        </EmptyState>
      )}

      <Modal open={!!open} onClose={() => setOpen(null)} title={open?.title} width={760}
        footer={open && (
          <div className="flex w-full gap-2">
            <Button icon={<Copy className="h-3.5 w-3.5" />} onClick={async () => { await copyText(post(open)); toast("Title, description and hashtags copied"); }}>Copy post text</Button>
            <Button icon={<FolderOpen className="h-3.5 w-3.5" />} onClick={() => api.post(`/autopilot/${run.id}/reveal?file=${encodeURIComponent(open.file)}`)}>Show in folder</Button>
            <a className="ml-auto" href={autopilotFile(run.id, open.file) + "&download=true"}><Button variant="primary">Download</Button></a>
          </div>
        )}>
        {open && (
          <div className="flex gap-5">
            <video key={open.file} src={autopilotFile(run.id, open.file, open.size)} controls autoPlay
              className="aspect-[9/16] w-[300px] shrink-0 rounded-lg bg-black" />
            <div className="min-w-0 space-y-3 text-[13px]">
              {open.hook && <div><div className="text-[11.5px] uppercase tracking-wide text-ink-500">Hook</div><div>{open.hook}</div></div>}
              {open.description && <div><div className="text-[11.5px] uppercase tracking-wide text-ink-500">Description</div><div className="text-ink-200">{open.description}</div></div>}
              {open.hashtags?.length > 0 && <div className="text-ember-300">{open.hashtags.join(" ")}</div>}
              <div className="num text-[12px] text-ink-500">{open.file} · {fmtDuration(open.duration)}{open.at ? ` · from ${open.at} in the source` : ""}{open.category ? ` · ${open.category}` : ""}</div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

function AutopilotPage() {
  const params = useSearchParams();
  const router = useRouter();
  const { data: runs, reload } = useApi<AutopilotRun[]>("/autopilot", 4000);
  const [picked, setSel] = useState<string | null>(params.get("run"));
  const sel = picked ?? runs?.[0]?.id ?? null; // default to the newest run without an extra render pass
  const select = (id: string) => { setSel(id); router.replace(`/autopilot?run=${id}`); };

  return (
    <Page>
      <PageHeader title="Autopilot" subtitle="Paste a link. ClipScout AI downloads it (or follows it live), finds the best moments, edits, exports and quality-checks every clip." />
      <AutopilotStart />
      <div className="mt-3"><ModeCompare /></div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[300px_1fr]">
        <div className="space-y-2.5">
          {runs?.length ? runs.map((r) => <RunRow key={r.id} run={r} active={r.id === sel} onSelect={() => select(r.id)} />)
            : <div className="text-[12.5px] text-ink-500">No runs yet.</div>}
        </div>
        <div>{sel ? <RunDetail onRetry={select} key={sel} id={sel} onRemoved={() => { setSel(null); router.replace("/autopilot"); reload(); }} /> : null}</div>
      </div>
    </Page>
  );
}

export default function AutopilotRoute() {
  return (
    <Suspense fallback={null}>
      <AutopilotPage />
    </Suspense>
  );
}
