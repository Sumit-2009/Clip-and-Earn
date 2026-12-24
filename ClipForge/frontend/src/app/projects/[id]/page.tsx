"use client";
import clsx from "clsx";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft, RefreshCw, Copy, Trash2, Download, Package, Plus, Pencil, Check, ChevronDown, Wand2, Cpu, Gamepad2,
  AlertTriangle, Scissors, MoreHorizontal, Square, RotateCcw,
} from "lucide-react";
import { Page } from "@/components/shell";
import { Badge, Button, Card, EmptyState, ErrorNote, Modal, Progress, Segmented, Spinner, StatusBadge, Label } from "@/components/ui";
import { ClipCard } from "@/components/clip-card";
import { JobLog, PipelineStages } from "@/components/jobs";
import { Preferences } from "@/components/preferences";
import { SourceIcon } from "@/components/project-card";
import { ExportOptionsForm, defaultExportOpts, toApiOpts, type ExportOpts } from "@/components/export-options";
import { useFeedback } from "@/components/feedback";
import { api, isActive, mediaUrl, type AppSettings, type Clip, type Job, type Project, type ProjectSettings, type SystemInfo } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtBytes, fmtDuration, fmtTime, parseTime } from "@/lib/format";

type Filter = "all" | "suggested" | "selected" | "rejected";

function SegmentPreview({ clip, projectId, onClose }: { clip: Clip | null; projectId: string; onClose: () => void }) {
  const ref = useRef<HTMLVideoElement>(null);
  // remounted per clip (see `key` at the call site), so the initial tab is chosen from the clip itself
  const [tab, setTab] = useState<"vertical" | "source">(clip?.has_preview ? "vertical" : "source");
  useEffect(() => {
    const v = ref.current;
    if (!v || !clip || tab !== "source") return;
    const onLoad = () => { v.currentTime = clip.start; v.play().catch(() => {}); };
    const onTime = () => { if (v.currentTime >= clip.end) v.pause(); };
    v.addEventListener("loadedmetadata", onLoad);
    v.addEventListener("timeupdate", onTime);
    if (v.readyState >= 1) onLoad();
    return () => { v.removeEventListener("loadedmetadata", onLoad); v.removeEventListener("timeupdate", onTime); };
  }, [clip, tab]);
  return (
    <Modal open={!!clip} onClose={onClose} title={clip?.title} width={tab === "vertical" ? 520 : 860}>
      {clip && (
        <div>
          <Segmented className="mb-3" size="sm" value={tab} onChange={setTab} options={[
            { value: "vertical", label: "Final vertical clip" }, { value: "source", label: "Original segment" },
          ]} />
          {tab === "vertical" ? (
            clip.has_preview ? (
              <>
                <video key={clip.preview_mtime ?? 0} src={mediaUrl(`/clips/${clip.id}/media/preview`, clip.preview_mtime)} controls autoPlay
                  className="mx-auto max-h-[68vh] rounded-lg bg-black" />
                <div className="mt-2 text-[12px] text-ink-400">
                  540p preview of the exported composition (layout, crop and captions).
                  {clip.preview_stale && <span className="text-warn"> Outdated — the clip was edited since; open the editor or re-render previews.</span>}
                </div>
              </>
            ) : <p className="py-10 text-center text-[13px] text-ink-400">The vertical preview is still being rendered — it appears here automatically.</p>
          ) : (
            <>
              <video ref={ref} src={mediaUrl(`/projects/${projectId}/media/proxy`)} controls className="w-full rounded-lg bg-black" />
              <div className="num mt-2 text-[12px] text-ink-400">Original segment {fmtTime(clip.start)} – {fmtTime(clip.end)} (source video)</div>
            </>
          )}
        </div>
      )}
    </Modal>
  );
}

function ManualClip({ project, open, onClose, onCreated }: { project: Project; open: boolean; onClose: () => void; onCreated: (c: Clip) => void }) {
  const ref = useRef<HTMLVideoElement>(null);
  const [start, setStart] = useState("0:00");
  const [end, setEnd] = useState("0:30");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const create = async () => {
    const s = parseTime(start), e = parseTime(end);
    if (s == null || e == null || e <= s) { setErr("Enter a valid start and end, e.g. 12:30 and 13:05"); return; }
    setBusy(true);
    try {
      const c = await api.post<Clip>(`/projects/${project.id}/clips`, { start: s, end: e });
      onCreated(c);
      onClose();
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  const fromPlayer = (which: "s" | "e") => {
    const t = ref.current?.currentTime ?? 0;
    (which === "s" ? setStart : setEnd)(fmtTime(t, true));
  };
  return (
    <Modal open={open} onClose={onClose} title="Create a clip manually" width={820}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={busy} onClick={create}>Create clip</Button></>}>
      <video ref={ref} src={mediaUrl(`/projects/${project.id}/media/proxy`)} controls className="w-full rounded-lg bg-black" />
      <div className="mt-4 grid grid-cols-2 gap-4">
        {(["s", "e"] as const).map((k) => (
          <div key={k}>
            <Label>{k === "s" ? "Start" : "End"}</Label>
            <div className="flex gap-2">
              <input className="field num py-1.5" value={k === "s" ? start : end} onChange={(e) => (k === "s" ? setStart : setEnd)(e.target.value)} />
              <Button size="sm" onClick={() => fromPlayer(k)}>Use playhead</Button>
            </div>
          </div>
        ))}
      </div>
      {err && <div className="mt-3"><ErrorNote>{err}</ErrorNote></div>}
    </Modal>
  );
}

export default function ProjectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  const { data: p, error, reload, setData } = useApi<Project>(`/projects/${id}`, (d) =>
    d && (d.status === "processing" || d.jobs?.some((j) => isActive(j.status))) ? 1500 : 6000);
  const { data: appSettings } = useApi<AppSettings>("/settings");
  const { data: sys } = useApi<SystemInfo>("/system");
  const [filter, setFilter] = useState<Filter>("all");
  const [sort, setSort] = useState<"score" | "time">("score");
  const [checked, setChecked] = useState<Set<string>>(new Set());
  const [preview, setPreview] = useState<Clip | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [newName, setNewName] = useState("");
  const [reprocessOpen, setReprocessOpen] = useState(false);
  const [rePrefs, setRePrefs] = useState<ProjectSettings | null>(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportOpts, setExportOpts] = useState<ExportOpts | null>(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const [showLog, setShowLog] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const procJob: Job | undefined = p?.jobs?.find((j) => j.kind === "process");
  const renderJobs = p?.jobs?.filter((j) => j.kind === "render" && isActive(j.status)) ?? [];
  const previewJob = p?.jobs?.find((j) => j.kind === "previews" && isActive(j.status));
  const needPreviews = (p?.clips ?? []).filter((c) => c.status !== "rejected" && (!c.has_preview || c.preview_stale)).length;
  const processing = !!procJob && isActive(procJob.status);

  const clips = useMemo(() => {
    let l = p?.clips ?? [];
    if (filter !== "all") l = l.filter((c) => c.status === filter);
    else l = l.filter((c) => c.status !== "rejected").concat(l.filter((c) => c.status === "rejected"));
    if (sort === "time") l = [...l].sort((a, b) => a.start - b.start);
    return l;
  }, [p, filter, sort]);
  const counts = useMemo(() => {
    const c = { all: 0, suggested: 0, selected: 0, rejected: 0 };
    p?.clips?.forEach((x) => { c.all++; c[x.status]++; });
    return c;
  }, [p]);

  if (error) return <Page><ErrorNote>{error}</ErrorNote></Page>;
  if (!p) return <Page><Spinner /></Page>;

  const updateClip = (patch: Partial<Clip> & { id: string }) =>
    setData((d) => (d ? { ...d, clips: d.clips?.map((c) => (c.id === patch.id ? { ...c, ...patch } : c)) } : d));

  const targetIds = checked.size ? [...checked] : (p.clips ?? []).filter((c) => c.status === "selected").map((c) => c.id);

  const rename = async () => {
    if (!newName.trim()) return setRenaming(false);
    await api.patch(`/projects/${id}`, { name: newName.trim() });
    setRenaming(false);
    reload();
  };

  const reprocess = async (mode: "moments" | "full", regenerate = false) => {
    setBusy(mode + regenerate);
    try {
      await api.post(`/projects/${id}/reprocess`, { mode, regenerate, settings: rePrefs ?? undefined });
      toast(mode === "full" ? "Full re-analysis started" : regenerate ? "Generating fresh candidates" : "Re-detecting moments");
      setReprocessOpen(false);
      reload();
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(null); }
  };

  const del = async () => {
    const r = await confirm({
      title: "Delete project?",
      body: <>This removes “{p.name}”, its analysis and clips from ClipScout AI. {p.meta?.referenced ? "Your original video file is not touched." : "The imported copy of the video is deleted."} Exported MP4 files are kept unless you choose to delete them too.</>,
      confirm: "Delete project", danger: true,
      extra: p.export_count ? { label: "Delete with exports", value: "exports" } : undefined,
    });
    if (!r) return;
    await api.del(`/projects/${id}?delete_exports=${r === "exports"}`);
    toast("Project deleted");
    router.push("/projects");
  };

  const duplicate = async () => {
    try {
      const np = await api.post<Project>(`/projects/${id}/duplicate`);
      toast("Project duplicated");
      router.push(`/projects/${np.id}`);
    } catch (e) { toast((e as Error).message, "bad"); }
  };

  const exportBatch = async () => {
    if (!exportOpts) return;
    setBusy("export");
    try {
      const jobs = await api.post<Job[]>(`/export/batch`, { clip_ids: targetIds, options: toApiOpts(exportOpts) });
      toast(`${jobs.length} export job${jobs.length === 1 ? "" : "s"} queued`);
      setExportOpen(false);
      reload();
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(null); }
  };

  const zip = async () => {
    try {
      await api.post(`/exports/zip`, { clip_ids: targetIds, name: p.name });
      toast("Packing ZIP — download it from the Processing Queue when ready", "info");
      router.push("/queue");
    } catch (e) { toast((e as Error).message, "bad"); }
  };

  const bulkStatus = async (status: Clip["status"]) => {
    await api.post(`/clips/bulk`, { ids: [...checked], status });
    setChecked(new Set());
    reload();
  };

  const a = p.analysis ?? {};
  const fc = a.faces?.facecam;

  return (
    <Page wide>
      <Link href="/projects" className="mb-4 inline-flex items-center gap-1.5 text-[12.5px] text-ink-400 hover:text-ink-100">
        <ArrowLeft className="h-3.5 w-3.5" /> Projects
      </Link>

      {/* Header */}
      <div className="mb-6 flex flex-wrap items-start gap-5">
        <div className="relative h-[86px] w-[152px] shrink-0 overflow-hidden rounded-lg border border-ink-800 bg-ink-875">
          {p.has_thumb && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={mediaUrl(`/projects/${p.id}/media/thumb`, p.updated_at)} alt="" className="h-full w-full object-cover" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          {renaming ? (
            <div className="flex max-w-lg gap-2">
              <input autoFocus className="field text-[16px]" value={newName} onChange={(e) => setNewName(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") rename(); if (e.key === "Escape") setRenaming(false); }} />
              <Button variant="primary" onClick={rename} icon={<Check className="h-4 w-4" />}>Save</Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <h1 className="truncate text-[21px] font-semibold tracking-tight">{p.name}</h1>
              <button className="text-ink-500 hover:text-ink-200 cursor-pointer" title="Rename" onClick={() => { setNewName(p.name); setRenaming(true); }}>
                <Pencil className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12.5px] text-ink-400">
            <StatusBadge status={processing ? procJob!.status : p.status} />
            <span className="inline-flex items-center gap-1.5"><SourceIcon type={p.source_type} />{p.source_type === "youtube" ? "URL import" : p.source_type === "livestream" ? "Livestream" : "Local file"}</span>
            {p.duration ? <span className="num">{fmtDuration(p.duration)}</span> : null}
            {p.width ? <span className="num">{p.width}×{p.height}</span> : null}
            {p.file_size ? <span className="num">{fmtBytes(p.file_size)}</span> : null}
            {p.settings.gaming_mode && <Badge tone="ember"><Gamepad2 className="h-3 w-3" />Gaming mode</Badge>}
            {p.source_url && <a href={p.source_url} target="_blank" rel="noreferrer" className="hover:text-ember-400 truncate max-w-xs">{p.source_url}</a>}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button icon={<RefreshCw className="h-3.5 w-3.5" />} disabled={processing} onClick={() => { setRePrefs(p.settings); setReprocessOpen(true); }}>Reprocess</Button>
          <div className="relative">
            <Button size="icon" onClick={() => setMenu(!menu)} aria-label="More"><MoreHorizontal className="h-4 w-4" /></Button>
            {menu && (
              <>
                <div className="fixed inset-0 z-10" onClick={() => setMenu(false)} />
                <div className="absolute right-0 z-20 mt-1 w-48 rounded-lg border border-ink-700 bg-ink-850 p-1 shadow-xl animate-in">
                  <button className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-[13px] hover:bg-ink-800 cursor-pointer" onClick={() => { setMenu(false); setNewName(p.name); setRenaming(true); }}><Pencil className="h-3.5 w-3.5" />Rename</button>
                  <button className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-[13px] hover:bg-ink-800 cursor-pointer disabled:opacity-40" disabled={processing} onClick={() => { setMenu(false); duplicate(); }}><Copy className="h-3.5 w-3.5" />Duplicate</button>
                  <button className="flex w-full items-center gap-2 rounded-md px-2.5 py-2 text-[13px] text-bad hover:bg-bad/10 cursor-pointer" onClick={() => { setMenu(false); del(); }}><Trash2 className="h-3.5 w-3.5" />Delete project</button>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Processing panel */}
      {procJob && (processing || procJob.status === "failed" || procJob.status === "cancelled") && (
        <Card className={clsx("mb-6 p-5", procJob.status === "failed" && "border-bad/40")}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-[14px] font-semibold">
                {procJob.status === "failed" ? "Processing failed" : procJob.status === "cancelled" ? "Processing cancelled" : procJob.name}
              </div>
              <div className="mt-1 text-[12.5px] text-ink-400">{procJob.operation}{processing && procJob.eta && procJob.eta > 5 ? ` · about ${fmtDuration(procJob.eta)} left` : ""}</div>
            </div>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="ghost" onClick={() => setShowLog(!showLog)}>{showLog ? "Hide" : "Show"} log</Button>
              {processing ? (
                <Button size="sm" variant="danger" icon={<Square className="h-3 w-3" />} onClick={async () => { await api.post(`/jobs/${procJob.id}/cancel`); reload(); }}>Cancel</Button>
              ) : (
                <Button size="sm" variant="primary" icon={<RotateCcw className="h-3 w-3" />} onClick={async () => { await api.post(`/jobs/${procJob.id}/retry`); reload(); }}>Retry</Button>
              )}
            </div>
          </div>
          <div className="mt-4 flex items-center gap-3">
            <Progress value={procJob.progress} tone={procJob.status === "failed" ? "bad" : "ember"} />
            <span className="num w-12 text-right text-[12.5px] text-ink-300">{Math.round(procJob.progress * 100)}%</span>
          </div>
          <div className="mt-4"><PipelineStages job={procJob} /></div>
          {procJob.status === "failed" && procJob.error && <div className="mt-4"><ErrorNote>{procJob.error.split("\n\n")[0]}</ErrorNote></div>}
          {showLog && <div className="mt-4"><JobLog jobId={procJob.id} active={processing} /></div>}
        </Card>
      )}

      {/* Analysis summary */}
      {p.status === "ready" && a.total_seconds != null && (
        <details className="group mb-6 rounded-[var(--radius-card)] border border-ink-800 bg-ink-900">
          <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3 text-[13px]">
            <Wand2 className="h-4 w-4 text-ember-500" />
            <span className="font-medium">Analysis</span>
            <span className="text-ink-400">
              {a.words?.toLocaleString()} words · {a.candidates?.toLocaleString()} candidate moments scored · {a.energy_peaks} energy peaks
              {a.scene_cuts != null ? ` · ${a.scene_cuts} scene cuts` : ""}
              {a.ai?.used ? ` · AI review: ${a.ai.provider}` : " · local analysis"}
            </span>
            <ChevronDown className="ml-auto h-4 w-4 text-ink-500 transition-transform group-open:rotate-180" />
          </summary>
          <div className="grid gap-x-8 gap-y-2 border-t border-ink-800 px-4 py-4 text-[12.5px] sm:grid-cols-2 lg:grid-cols-4">
            <div><span className="text-ink-500">Language</span> <span className="ml-1">{a.language}</span></div>
            <div className="flex items-center gap-1.5"><Cpu className="h-3.5 w-3.5 text-ink-500" /><span className="text-ink-500">Speech model</span> <span>{a.whisper_model} · {a.whisper_device}/{a.compute_type}</span></div>
            <div><span className="text-ink-500">Silence</span> <span className="num ml-1">{Math.round((a.silence_ratio ?? 0) * 100)}%</span></div>
            <div><span className="text-ink-500">Faces visible</span> <span className="num ml-1">{Math.round((a.faces?.face_ratio ?? 0) * 100)}%</span>{fc ? <Badge tone="ok" className="ml-2">facecam detected</Badge> : null}</div>
            <div><span className="text-ink-500">Processing time</span> <span className="num ml-1">{fmtDuration(a.total_seconds)}</span></div>
            <div><span className="text-ink-500">Content style</span> <span className="ml-1">{a.style}</span></div>
            {a.ai?.error && <div className="sm:col-span-2 flex items-center gap-1.5 text-warn"><AlertTriangle className="h-3.5 w-3.5" />AI review failed: {a.ai.error}</div>}
            {a.keywords && a.keywords.length > 0 && <div className="sm:col-span-2 lg:col-span-4"><span className="text-ink-500">Topics</span> <span className="ml-1 text-ink-300">{a.keywords.join(", ")}</span></div>}
            <div className="sm:col-span-2 lg:col-span-4 text-ink-500">Scores are an internal ranking indicator built from the transcript, audio energy and visuals — not a prediction of views.</div>
          </div>
        </details>
      )}

      {/* Clip toolbar */}
      {(p.clips?.length ?? 0) > 0 && (
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Segmented value={filter} onChange={setFilter} options={[
            { value: "all", label: `All ${counts.all}` }, { value: "suggested", label: `Suggested ${counts.suggested}` },
            { value: "selected", label: `Selected ${counts.selected}` }, { value: "rejected", label: `Rejected ${counts.rejected}` },
          ]} />
          <Segmented size="sm" value={sort} onChange={setSort} options={[{ value: "score", label: "By score" }, { value: "time", label: "By time" }]} />
          {checked.size > 0 && (
            <div className="flex items-center gap-1.5 rounded-lg border border-ink-700 bg-ink-875 px-2 py-1 text-[12.5px] animate-in">
              <span className="px-1 text-ink-300">{checked.size} checked</span>
              <Button size="sm" variant="ghost" onClick={() => bulkStatus("selected")}>Select</Button>
              <Button size="sm" variant="ghost" onClick={() => bulkStatus("rejected")}>Reject</Button>
              <Button size="sm" variant="ghost" onClick={() => setChecked(new Set())}>Clear</Button>
            </div>
          )}
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setManualOpen(true)} disabled={!p.has_media}>Manual clip</Button>
            <Button icon={<Package className="h-3.5 w-3.5" />} disabled={!targetIds.length} onClick={zip}
              title="ZIP the latest export of each checked/selected clip">ZIP</Button>
            <Button variant="primary" icon={<Download className="h-3.5 w-3.5" />} disabled={!targetIds.length}
              onClick={() => { setExportOpts(exportOpts ?? defaultExportOpts(appSettings)); setExportOpen(true); }}>
              Export {checked.size ? "checked" : "selected"} ({targetIds.length})
            </Button>
          </div>
        </div>
      )}
      {renderJobs.length > 0 && (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-ink-800 bg-ink-900 px-4 py-2.5 text-[12.5px]">
          <Spinner className="h-3.5 w-3.5 text-ember-500" />
          <span>{renderJobs.length} render{renderJobs.length > 1 ? "s" : ""} in progress — {renderJobs[0].name} ({Math.round(renderJobs[0].progress * 100)}%)</span>
          <Link href="/queue" className="ml-auto text-ink-400 hover:text-ember-400">View queue</Link>
        </div>
      )}
      {previewJob ? (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-ink-800 bg-ink-900 px-4 py-2.5 text-[12.5px]">
          <Spinner className="h-3.5 w-3.5 text-ember-500" />
          <span className="shrink-0">Rendering 9:16 previews</span>
          <Progress value={previewJob.progress} className="max-w-xs" />
          <span className="num text-ink-400">{Math.round(previewJob.progress * 100)}%</span>
          <span className="truncate text-ink-500">{previewJob.operation}</span>
        </div>
      ) : needPreviews > 0 && !processing && (p.clips?.length ?? 0) > 0 ? (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-ink-800 bg-ink-900 px-4 py-2.5 text-[12.5px]">
          <span className="text-ink-300">{needPreviews} clip{needPreviews > 1 ? "s" : ""} without an up-to-date vertical preview.</span>
          <Button size="sm" className="ml-auto" onClick={async () => { await api.post(`/projects/${p.id}/previews`); reload(); }}>Render previews</Button>
        </div>
      ) : null}

      {/* Clips */}
      {(p.clips?.length ?? 0) === 0 ? (
        processing ? null : (
          <Card>
            <EmptyState icon={<Scissors className="h-6 w-6" />} title={p.status === "failed" ? "No clips yet" : "No clips found"}
              action={<div className="flex gap-2">
                <Button onClick={() => { setRePrefs(p.settings); setReprocessOpen(true); }}>Adjust preferences</Button>
                <Button variant="ghost" onClick={() => setManualOpen(true)} disabled={!p.has_media}>Create manually</Button>
              </div>}>
              {p.status === "failed" ? "Fix the problem above and press Retry." : "Try shorter clip durations, a different style, or higher density."}
            </EmptyState>
          </Card>
        )
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">
          {clips.map((c) => (
            <ClipCard key={c.id} clip={c} onChange={updateClip} onPreview={setPreview} rendering={!!previewJob}
              checked={checked.has(c.id)}
              onCheck={(v) => setChecked((s) => { const n = new Set(s); if (v) n.add(c.id); else n.delete(c.id); return n; })} />
          ))}
        </div>
      )}

      <SegmentPreview key={preview?.id ?? "none"} clip={preview} projectId={p.id} onClose={() => setPreview(null)} />
      {manualOpen && <ManualClip project={p} open={manualOpen} onClose={() => setManualOpen(false)} onCreated={() => { reload(); toast("Clip created"); }} />}

      <Modal open={reprocessOpen} onClose={() => setReprocessOpen(false)} title="Reprocess project" width={720}
        footer={<>
          <Button variant="ghost" onClick={() => setReprocessOpen(false)}>Cancel</Button>
          <Button loading={busy === "fulltrue" || busy === "fullfalse"} onClick={() => reprocess("full")} title="Re-transcribe and re-analyze everything">Full re-analysis</Button>
          <Button loading={busy === "momentstrue"} onClick={() => reprocess("moments", true)} title="Replace unselected suggestions with different moments">Fresh candidates</Button>
          <Button variant="primary" loading={busy === "momentsfalse"} onClick={() => reprocess("moments")}>Re-detect moments</Button>
        </>}>
        <p className="mb-5 text-[13px] text-ink-400">
          Re-detecting reuses the existing transcript and analysis, so it only takes seconds. Selected, rejected, edited and manual clips are kept.
          Use full re-analysis after changing the speech model or language.
        </p>
        {rePrefs && <Preferences value={rePrefs} onChange={setRePrefs} />}
      </Modal>

      <Modal open={exportOpen} onClose={() => setExportOpen(false)} title={`Export ${targetIds.length} clip${targetIds.length === 1 ? "" : "s"}`} width={560}
        footer={<><Button variant="ghost" onClick={() => setExportOpen(false)}>Cancel</Button><Button variant="primary" loading={busy === "export"} onClick={exportBatch}>Queue exports</Button></>}>
        {exportOpts && <ExportOptionsForm value={exportOpts} onChange={setExportOpts} nvenc={!!sys?.encoders.h264_nvenc} />}
        <p className="mt-4 text-[12px] text-ink-500">Each clip uses its own layout, crop and caption settings. Existing files are never overwritten — duplicates get a “(2)” suffix.</p>
      </Modal>
    </Page>
  );
}
