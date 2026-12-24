"use client";
import clsx from "clsx";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft, Play, Pause, SkipBack, Repeat, Volume2, VolumeX, ChevronLeft, ChevronRight, Check, X, Crop, Type,
  FileText, Share2, Download, Loader2, Lock, Unlock, ScanFace, Copy, RotateCcw, FolderOpen, Film, Clapperboard,
} from "lucide-react";
import { Timeline } from "@/components/editor/timeline";
import { Badge, Button, ErrorNote, Label, Progress, ScoreRing, Segmented, Spinner, Toggle } from "@/components/ui";
import { ExportOptionsForm, defaultExportOpts, presetForAspect, toApiOpts, type ExportOpts } from "@/components/export-options";
import { useFeedback } from "@/components/feedback";
import { CaptionOverlay, PresetTile } from "@/lib/captions";
import { ASPECTS, SAFE, cropWindowNorm, drawFrame, trackCenter, type TrackPath } from "@/lib/geometry";
import {
  api, ApiError, isActive, mediaUrl, type AppSettings, type CaptionPage, type CaptionStyle, type ClipDetail, type Edit,
  type Job, type Options, type Segment, type SystemInfo,
} from "@/lib/api";
import { useApi, copyText } from "@/lib/hooks";
import { clamp, fmtBytes, fmtTime, parseTime } from "@/lib/format";

type Tab = "reframe" | "captions" | "transcript" | "details" | "export";

// ------------------------------------------------------------------------------------------
function TimeInput({ value, onCommit, className }: { value: number; onCommit: (v: number) => void; className?: string }) {
  // While focused the user edits a draft; otherwise the field always shows the current value.
  const [txt, setTxt] = useState("");
  const [focus, setFocus] = useState(false);
  const commit = () => {
    const v = parseTime(txt);
    if (v != null) onCommit(v);
  };
  return (
    <input className={clsx("field num py-1 text-center", className)} value={focus ? txt : fmtTime(value, true)}
      onFocus={() => { setTxt(fmtTime(value, true)); setFocus(true); }} onBlur={() => { setFocus(false); commit(); }}
      onChange={(e) => setTxt(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()} />
  );
}

function ColorField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center justify-between gap-2 rounded-lg border border-ink-800 bg-ink-925 px-2.5 py-1.5 text-[12.5px] text-ink-300">
      {label}
      <span className="flex items-center gap-2">
        <span className="num text-[11px] text-ink-500">{value.toUpperCase()}</span>
        <input type="color" value={value} onChange={(e) => onChange(e.target.value)} className="h-6 w-7 cursor-pointer rounded border-0 bg-transparent p-0" />
      </span>
    </label>
  );
}

function Slider({ label, value, min, max, step, onChange, fmt }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; fmt?: (v: number) => string }) {
  return (
    <div>
      <Label hint={<span className="num">{fmt ? fmt(value) : value}</span>}>{label}</Label>
      <input type="range" className="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </div>
  );
}

// ------------------------------------------------------------------------------------------
export default function Editor() {
  const { id: projectId, clipId } = useParams<{ id: string; clipId: string }>();
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  const { data: options } = useApi<Options>("/options");
  const { data: appSettings } = useApi<AppSettings>("/settings");
  const { data: sys } = useApi<SystemInfo>("/system");

  const [clip, setClip] = useState<ClipDetail | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [style, setStyle] = useState<CaptionStyle | null>(null);
  const [range, setRange] = useState<{ start: number; end: number } | null>(null);
  const [pages, setPages] = useState<CaptionPage[]>([]);
  const [fitted, setFitted] = useState<{ position_y: number; max_chars: number } | null>(null);
  const [showSafe, setShowSafe] = useState(true);
  const [wordsVersion, setWordsVersion] = useState(0);
  const [track, setTrack] = useState<{ path: TrackPath; face_ratio: number; start: number } | null>(null);
  // key of the last finished face-track request and whether it failed; loading is derived from it
  const [trackDone, setTrackDone] = useState<{ key: string; error: boolean } | null>(null);
  const [saveState, setSaveState] = useState<"saved" | "saving" | "unsaved" | "error">("saved");
  const [tab, setTab] = useState<Tab>("reframe");
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loop, setLoop] = useState(true);
  const [muted, setMuted] = useState(false);
  const [stageW, setStageW] = useState(360);
  const [videoReady, setVideoReady] = useState(false);
  const [videoErr, setVideoErr] = useState(false);
  const [srcAspect, setSrcAspect] = useState(16 / 9);

  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const srcCanvasRef = useRef<HTMLCanvasElement>(null);
  const stageBoxRef = useRef<HTMLDivElement>(null);
  const needsDraw = useRef(true);
  const lastSaved = useRef<string>("");
  // Latest values for the requestAnimationFrame loop (updated after render, never during it).
  const st = useRef({ edit, track, range, loop });
  useLayoutEffect(() => {
    st.current = { edit, track, range, loop };
    needsDraw.current = true;
  }, [edit, track, range, loop]);

  // ---------------- load ----------------
  const load = useCallback(async () => {
    try {
      const c = await api.get<ClipDetail>(`/clips/${clipId}`);
      setClip(c);
      setEdit(c.edit_merged);
      setStyle(c.caption_style_merged);
      setRange({ start: c.start, end: c.end });
      lastSaved.current = JSON.stringify({ e: c.edit_merged, s: c.caption_style_merged, r: [c.start, c.end] });
      setSaveState("saved");
    } catch (e) {
      setLoadErr((e as Error).message);
    }
  }, [clipId]);
  useEffect(() => {
    const t = setTimeout(load, 0);
    return () => clearTimeout(t);
  }, [load]);

  // ---------------- autosave ----------------
  useEffect(() => {
    if (!clip || !edit || !style || !range) return;
    const sig = JSON.stringify({ e: edit, s: style, r: [range.start, range.end] });
    if (sig === lastSaved.current) return;
    setSaveState("unsaved");
    const t = setTimeout(async () => {
      setSaveState("saving");
      try {
        const body: Record<string, unknown> = { edit: { ...edit, caption_style: style } };
        if (range.start !== clip.start || range.end !== clip.end) Object.assign(body, { start: range.start, end: range.end });
        const c = await api.patch<ClipDetail>(`/clips/${clipId}`, body);
        lastSaved.current = sig;
        setClip((old) => (old ? { ...old, start: c.start, end: c.end, duration: c.duration, transcript: c.transcript, segments: c.segments, words: c.words } : c));
        setSaveState("saved");
      } catch (e) {
        setSaveState("error");
        toast((e as Error).message, "bad");
      }
    }, 650);
    return () => clearTimeout(t);
  }, [edit, style, range, clip, clipId, toast]);

  // ---------------- caption layout (single source of truth = backend) ----------------
  useEffect(() => {
    if (!style || !range) return;
    let off = false;
    const t = setTimeout(async () => {
      try {
        const r = await api.post<{ pages: CaptionPage[]; fitted: { position_y: number; max_chars: number } }>(
          `/clips/${clipId}/caption-layout`, { style, start: range.start, end: range.end, aspect: edit?.aspect });
        if (!off) { setPages(r.pages); setFitted(r.fitted); }
      } catch { /* ignore */ }
    }, 180);
    return () => { off = true; clearTimeout(t); };
  }, [style, range, clipId, wordsVersion, edit?.aspect]);

  // ---------------- face track ----------------
  const wantTrack = !!edit && edit.layout === "crop" && edit.reframe === "auto" && !edit.lock;
  const trackKey = edit && range ? `${clipId}|${edit.aspect}|${clip?.start}|${clip?.end}` : "";
  const trackState: "idle" | "loading" | "error" =
    !wantTrack ? "idle" : trackDone?.key !== trackKey ? "loading" : trackDone.error ? "error" : "idle";
  useEffect(() => {
    if (!wantTrack || !clip || !edit) return;
    let off = false;
    const key = trackKey;
    api.post<{ path: TrackPath; face_ratio: number }>(`/clips/${clipId}/track`, { edit: { aspect: edit.aspect } })
      .then((r) => { if (!off) { setTrack({ ...r, start: clip.start }); setTrackDone({ key, error: false }); } })
      .catch(() => { if (!off) setTrackDone({ key, error: true }); });
    return () => { off = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantTrack, trackKey, clipId]);

  // ---------------- stage sizing ----------------
  const aspect = edit ? ASPECTS[edit.aspect] ?? 9 / 16 : 9 / 16;
  useEffect(() => {
    const el = stageBoxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
      const maxH = Math.min(r.height, window.innerHeight - 330);
      const w = Math.min(r.width, maxH * aspect);
      setStageW(Math.max(200, Math.floor(w)));
      needsDraw.current = true;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [aspect, clip]);
  const stageH = Math.round(stageW / aspect);

  // ---------------- render loop ----------------
  useEffect(() => {
    let raf = 0;
    let lastUi = 0;
    const loopFn = (now: number) => {
      const v = videoRef.current;
      const { edit: e, track: tr, range: rg, loop: lp } = st.current;
      if (v && e && rg) {
        if (!v.paused && v.currentTime >= rg.end) {
          if (lp) v.currentTime = rg.start;
          else { v.pause(); v.currentTime = rg.end; }
        }
        if (needsDraw.current || !v.paused) {
          const rel = v.currentTime - (tr?.start ?? rg.start);
          const center = tr ? trackCenter(tr.path, rel) : null;
          const c = canvasRef.current;
          const ctx = c?.getContext("2d");
          if (c && ctx) drawFrame(ctx, v, e, c.width, c.height, center);
          const sc = srcCanvasRef.current;
          const sctx = sc?.getContext("2d");
          if (sc && sctx && v.videoWidth) drawSource(sctx, v, e, sc.width, sc.height, center);
          needsDraw.current = false;
        }
        if (now - lastUi > 50) {
          lastUi = now;
          setTime(v.currentTime);
        }
      }
      raf = requestAnimationFrame(loopFn);
    };
    raf = requestAnimationFrame(loopFn);
    return () => cancelAnimationFrame(raf);
  }, []);
  useEffect(() => { needsDraw.current = true; }, [edit, stageW, tab]);

  // ---------------- transport ----------------
  const seek = useCallback((t: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = clamp(t, 0, clip?.project.duration ?? t);
    needsDraw.current = true;
  }, [clip]);
  const toggle = useCallback(() => {
    const v = videoRef.current;
    if (!v || !range) return;
    if (v.paused) {
      if (v.currentTime >= range.end - 0.05 || v.currentTime < range.start - 30) v.currentTime = range.start;
      v.play().catch(() => {});
    } else v.pause();
  }, [range]);

  const setStart = useCallback((s: number) => setRange((r) => (r ? { start: clamp(s, 0, r.end - 1), end: r.end } : r)), []);
  const setEnd = useCallback((e: number) => setRange((r) => (r ? { start: r.start, end: clamp(e, r.start + 1, clip?.project.duration ?? e) } : r)), [clip]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (e.target as HTMLElement)?.isContentEditable) return;
      const v = videoRef.current;
      if (!v) return;
      if (e.code === "Space") { e.preventDefault(); toggle(); }
      else if (e.key === "ArrowLeft") { seek(v.currentTime - (e.shiftKey ? 5 : 1)); }
      else if (e.key === "ArrowRight") { seek(v.currentTime + (e.shiftKey ? 5 : 1)); }
      else if (e.key === "i" || e.key === "I") setStart(v.currentTime);
      else if (e.key === "o" || e.key === "O") setEnd(v.currentTime);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [toggle, seek, setStart, setEnd]);

  // start at clip start once metadata is loaded
  const onMeta = () => {
    const v = videoRef.current;
    if (v && range) {
      v.currentTime = range.start;
      setVideoReady(true);
      if (v.videoWidth) setSrcAspect(v.videoWidth / v.videoHeight);
      needsDraw.current = true;
    }
  };

  // ---------------- stage drag (reposition crop) ----------------
  const dragRef = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const onStageDown = (e: React.PointerEvent) => {
    if (!edit || edit.layout === "fit_blur") return;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    let ox = edit.offset_x;
    const oy = edit.offset_y;
    if (edit.reframe === "auto" && track) {
      const c = trackCenter(track.path, time - track.start);
      if (c) ox = c[0];
    }
    dragRef.current = { x: e.clientX, y: e.clientY, ox, oy };
  };
  const onStageMove = (e: React.PointerEvent) => {
    const d = dragRef.current;
    const v = videoRef.current;
    if (!d || !edit || !v?.videoWidth) return;
    const win = cropWindowNorm({ ...edit, reframe: "manual" }, v.videoWidth, v.videoHeight, null);
    const dx = ((e.clientX - d.x) / stageW) * win.w;
    const dy = ((e.clientY - d.y) / stageH) * win.h;
    setEdit({ ...edit, reframe: "manual", offset_x: clamp(d.ox - dx, 0, 1), offset_y: clamp(d.oy - dy, 0, 1) });
  };
  const onStageUp = () => { dragRef.current = null; };

  if (loadErr) return <div className="p-8"><ErrorNote>{loadErr}</ErrorNote></div>;
  if (!clip || !edit || !style || !range) return <div className="p-8"><Spinner /></div>;

  const P = clip.project;
  const rel = time - range.start;
  const sibIdx = clip.siblings.findIndex((s) => s.id === clip.id);
  const prev = sibIdx > 0 ? clip.siblings[sibIdx - 1] : null;
  const next = sibIdx >= 0 && sibIdx < clip.siblings.length - 1 ? clip.siblings[sibIdx + 1] : null;
  const setE = (p: Partial<Edit>) => setEdit({ ...edit, ...p });
  const setS = (p: Partial<CaptionStyle>) => setStyle({ ...style, ...p, preset: p.preset ?? "custom" });

  const setStatus = async (status: "selected" | "rejected" | "suggested") => {
    setClip({ ...clip, status });
    await api.patch(`/clips/${clip.id}`, { status }).catch((e) => toast((e as Error).message, "bad"));
  };

  return (
    <div className="flex h-screen flex-col">
      {/* Top bar */}
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-ink-850 bg-ink-925 px-4">
        <Link href={`/projects/${projectId}`} className="flex items-center gap-1.5 text-[12.5px] text-ink-400 hover:text-ink-100">
          <ArrowLeft className="h-3.5 w-3.5" /> <span className="max-w-40 truncate">{P.name}</span>
        </Link>
        <div className="h-5 w-px bg-ink-800" />
        {clip.origin === "auto" && <ScoreRing score={clip.score} size={32} />}
        <div className="min-w-0">
          <div className="truncate text-[14px] font-medium">{clip.title}</div>
          <div className="num text-[11.5px] text-ink-500">{fmtTime(range.start, true)} → {fmtTime(range.end, true)} · {(range.end - range.start).toFixed(1)}s</div>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <span className={clsx("text-[12px]", saveState === "error" ? "text-bad" : "text-ink-500")}>
            {saveState === "saved" ? "All changes saved" : saveState === "saving" ? "Saving…" : saveState === "unsaved" ? "Unsaved" : "Save failed"}
          </span>
          <Button size="sm" variant={clip.status === "selected" ? "primary" : "secondary"} icon={<Check className="h-3.5 w-3.5" />}
            onClick={() => setStatus(clip.status === "selected" ? "suggested" : "selected")}>{clip.status === "selected" ? "Selected" : "Select"}</Button>
          <Button size="sm" variant="ghost" icon={<X className="h-3.5 w-3.5" />} onClick={() => setStatus(clip.status === "rejected" ? "suggested" : "rejected")}>
            {clip.status === "rejected" ? "Rejected" : "Reject"}
          </Button>
          <div className="h-5 w-px bg-ink-800" />
          <Button size="icon" variant="ghost" disabled={!prev} title="Previous clip" onClick={() => prev && router.push(`/projects/${projectId}/clips/${prev.id}`)}><ChevronLeft className="h-4 w-4" /></Button>
          <span className="num text-[12px] text-ink-500">{sibIdx + 1}/{clip.siblings.length}</span>
          <Button size="icon" variant="ghost" disabled={!next} title="Next clip" onClick={() => next && router.push(`/projects/${projectId}/clips/${next.id}`)}><ChevronRight className="h-4 w-4" /></Button>
          <Button size="sm" variant="primary" icon={<Download className="h-3.5 w-3.5" />} onClick={() => setTab("export")}>Export</Button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Left: stage + timeline */}
        <div className="flex min-w-0 flex-1 flex-col">
          <div ref={stageBoxRef} className="relative flex min-h-0 flex-1 items-center justify-center bg-ink-950 p-5">
            <div className="relative overflow-hidden rounded-md shadow-[0_0_0_1px_var(--color-ink-800),0_20px_60px_rgba(0,0,0,0.5)]"
              style={{ width: stageW, height: stageH }}
              onPointerDown={onStageDown} onPointerMove={onStageMove} onPointerUp={onStageUp}
              title={edit.layout !== "fit_blur" ? "Drag to reposition the crop" : undefined}>
              <canvas ref={canvasRef} width={Math.round(stageW * 1.5)} height={Math.round(stageH * 1.5)} className={clsx("h-full w-full", edit.layout !== "fit_blur" && "cursor-grab active:cursor-grabbing")} />
              <CaptionOverlay pages={pages} style={fitted ? { ...style, position_y: fitted.position_y } : style} t={rel} width={stageW} height={stageH} />
              {showSafe && <SafeGuides aspect={edit.aspect} />}
              <div className="absolute right-2 top-2 flex items-center gap-1.5">
                <span className="rounded bg-black/70 px-1.5 py-0.5 text-[10.5px] font-medium text-ink-200 num">
                  {edit.aspect === "9:16" ? "1080×1920" : edit.aspect === "1:1" ? "1080×1080" : "1920×1080"}
                </span>
                <button onPointerDown={(e) => e.stopPropagation()} onClick={() => setShowSafe(!showSafe)}
                  className={clsx("rounded px-1.5 py-0.5 text-[10.5px] font-medium cursor-pointer", showSafe ? "bg-ember-500 text-white" : "bg-black/70 text-ink-300")}
                  title="Show the areas covered by Reels / Shorts / TikTok interface">
                  Safe zones
                </button>
              </div>
              {!videoReady && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-ink-950 text-[12.5px] text-ink-400">
                  {videoErr ? (
                    <span className="max-w-[80%] text-center">This browser can’t play the preview file. Use Reprocess → “Re-detect moments” on the project to build a compatible preview.</span>
                  ) : P.has_proxy ? <><Spinner /> Loading video…</> : <>Preview video not ready yet — the project is still processing.</>}
                </div>
              )}
              {wantTrack && trackState === "loading" && (
                <div className="absolute left-2 top-2 flex items-center gap-1.5 rounded-md bg-black/70 px-2 py-1 text-[11px]"><Loader2 className="h-3 w-3 animate-spin" />Tracking faces…</div>
              )}
            </div>
            {/* Kept rendered (not display:none) so browsers keep decoding frames for the canvas. */}
            <video ref={videoRef} src={mediaUrl(`/projects/${projectId}/media/proxy`)} preload="auto" muted={muted} playsInline
              onLoadedMetadata={onMeta} onSeeked={() => (needsDraw.current = true)} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
              onLoadedData={() => (needsDraw.current = true)} onError={() => setVideoErr(true)}
              className="pointer-events-none absolute bottom-0 left-0 h-[2px] w-[2px] opacity-[0.01]" />
          </div>
          <div className="shrink-0 border-t border-ink-850 bg-ink-925 px-5 pb-4 pt-3">
            <div className="mb-3 flex items-center gap-2">
              <Button size="icon" variant="ghost" title="Go to start" onClick={() => seek(range.start)}><SkipBack className="h-4 w-4" /></Button>
              <Button size="icon" variant="primary" title="Play / pause (Space)" onClick={toggle}>
                {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-current" />}
              </Button>
              <Button size="icon" variant="ghost" title="Loop clip" onClick={() => setLoop(!loop)} className={loop ? "text-ember-400" : ""}><Repeat className="h-4 w-4" /></Button>
              <Button size="icon" variant="ghost" title="Mute" onClick={() => setMuted(!muted)}>{muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}</Button>
              <span className="num ml-2 text-[13px]">{fmtTime(Math.max(0, rel), true)} <span className="text-ink-500">/ {fmtTime(range.end - range.start, true)}</span></span>
              <div className="ml-auto flex items-center gap-2 text-[12px] text-ink-400">
                <span>Start</span>
                <Button size="sm" variant="ghost" onClick={() => setStart(range.start - 1)} title="Extend start by 1s">−1s</Button>
                <TimeInput value={range.start} onCommit={setStart} className="w-24" />
                <Button size="sm" variant="ghost" onClick={() => setStart(range.start + 1)} title="Shorten start by 1s">+1s</Button>
                <Button size="sm" onClick={() => setStart(time)} title="Set start at playhead (I)">In</Button>
                <span className="ml-3">End</span>
                <Button size="sm" variant="ghost" onClick={() => setEnd(range.end - 1)} title="Shorten end by 1s">−1s</Button>
                <TimeInput value={range.end} onCommit={setEnd} className="w-24" />
                <Button size="sm" variant="ghost" onClick={() => setEnd(range.end + 1)} title="Extend end by 1s">+1s</Button>
                <Button size="sm" onClick={() => setEnd(time)} title="Set end at playhead (O)">Out</Button>
              </div>
            </div>
            <Timeline projectId={projectId} duration={P.duration} start={range.start} end={range.end} time={time} pages={pages}
              onSeek={seek} onRange={(s, e) => setRange({ start: s, end: e })} />
            <div className="mt-1.5 text-[11px] text-ink-600">Space play/pause · ←/→ seek (Shift = 5s) · I / O set in & out · drag the handles to trim</div>
          </div>
        </div>

        {/* Right: panels */}
        <aside className="flex w-[400px] shrink-0 flex-col border-l border-ink-850 bg-ink-925">
          <div className="grid shrink-0 grid-cols-5 border-b border-ink-850">
            {([
              ["reframe", Crop, "Reframe"], ["captions", Type, "Captions"], ["transcript", FileText, "Text"],
              ["details", Share2, "Social"], ["export", Download, "Export"],
            ] as const).map(([k, Icon, l]) => (
              <button key={k} onClick={() => setTab(k)} className={clsx(
                "flex flex-col items-center gap-1 py-2.5 text-[11.5px] transition-colors cursor-pointer border-b-2",
                tab === k ? "border-ember-500 text-ink-50" : "border-transparent text-ink-500 hover:text-ink-200",
              )}>
                <Icon className="h-4 w-4" />{l}
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            {tab === "reframe" && (
              <ReframePanel edit={edit} setE={setE} gaming={P.settings.gaming_mode} detectedFacecam={P.facecam}
                track={track} trackState={trackState} srcCanvasRef={srcCanvasRef} srcAspect={srcAspect} />
            )}
            {tab === "captions" && options && <CaptionPanel style={style} setS={setS} setStyle={setStyle} options={options} />}
            {tab === "transcript" && (
              <TranscriptPanel key={`${clip.start}-${clip.end}-${wordsVersion}`} clip={clip} onSeek={seek} onSaved={(c) => { setClip({ ...clip, segments: c.segments, words: c.words, transcript: c.transcript, custom_words: c.custom_words }); setWordsVersion((v) => v + 1); }} style={style} setS={setS} />
            )}
            {tab === "details" && <DetailsPanel clip={clip} onSaved={(c) => setClip({ ...clip, title: c.title, social: c.social })} />}
            {tab === "export" && (
              <ExportPanel clip={clip} appSettings={appSettings} nvenc={!!sys?.encoders.h264_nvenc} aspect={edit.aspect}
                onExportsChanged={async () => { const c = await api.get<ClipDetail>(`/clips/${clip.id}`); setClip((o) => (o ? { ...o, exports: c.exports, has_preview: c.has_preview, preview_mtime: c.preview_mtime } : o)); }}
                confirm={confirm} toast={toast} saveState={saveState} />
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------
/** Shaded zones where platform UI (header, caption/username block, action buttons) covers the video. */
function SafeGuides({ aspect }: { aspect: string }) {
  const s = SAFE[aspect] ?? SAFE["9:16"];
  const label = aspect === "9:16" ? "Reels · Shorts · TikTok UI" : "keep text inside";
  const zone = "absolute bg-[repeating-linear-gradient(135deg,rgba(242,96,92,0.20)_0_6px,rgba(242,96,92,0.08)_6px_12px)]";
  return (
    <div className="pointer-events-none absolute inset-0">
      <div className={zone} style={{ left: 0, right: 0, top: 0, height: `${s.top * 100}%` }} />
      <div className={zone} style={{ left: 0, right: 0, bottom: 0, height: `${s.bottom * 100}%` }} />
      <div className={zone} style={{ right: 0, top: `${s.top * 100}%`, bottom: `${s.bottom * 100}%`, width: `${s.right * 100}%` }} />
      <div className={zone} style={{ left: 0, top: `${s.top * 100}%`, bottom: `${s.bottom * 100}%`, width: `${s.left * 100}%` }} />
      <div className="absolute border border-dashed border-white/40"
        style={{ left: `${s.left * 100}%`, right: `${s.right * 100}%`, top: `${s.top * 100}%`, bottom: `${s.bottom * 100}%` }} />
      <span className="absolute left-1.5 text-[9.5px] font-medium uppercase tracking-wide text-white/70" style={{ bottom: `calc(${s.bottom * 100}% - 15px)` }}>
        {label}
      </span>
    </div>
  );
}

function drawSource(ctx: CanvasRenderingContext2D, v: HTMLVideoElement, e: Edit, W: number, H: number, center: [number, number] | null) {
  ctx.drawImage(v, 0, 0, W, H);
  ctx.fillStyle = "rgba(0,0,0,0.45)";
  ctx.fillRect(0, 0, W, H);
  const wholeFrame = e.layout === "fit_blur" || ((e.layout === "split" || e.layout === "facecam_overlay") && e.gameplay_fit === "fit");
  if (!wholeFrame) {
    const r = cropWindowNorm(e, v.videoWidth, v.videoHeight, center);
    ctx.drawImage(v, r.x * v.videoWidth, r.y * v.videoHeight, r.w * v.videoWidth, r.h * v.videoHeight, r.x * W, r.y * H, r.w * W, r.h * H);
    ctx.strokeStyle = "#ff6a2b";
    ctx.lineWidth = 2;
    ctx.strokeRect(r.x * W + 1, r.y * H + 1, r.w * W - 2, r.h * H - 2);
  } else {
    ctx.drawImage(v, 0, 0, W, H);
  }
  if (e.facecam && (e.layout === "split" || e.layout === "facecam_overlay")) {
    const f = e.facecam;
    ctx.strokeStyle = "#3ecf8e";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 3]);
    ctx.strokeRect(f.x * W, f.y * H, f.w * W, f.h * H);
    ctx.setLineDash([]);
    ctx.fillStyle = "#3ecf8e";
    ctx.fillRect((f.x + f.w) * W - 7, (f.y + f.h) * H - 7, 9, 9);
  }
}

const LAYOUTS: { id: string; label: string; desc: string; patch: Partial<Edit>; match: (e: Edit) => boolean }[] = [
  { id: "full", label: "Full-screen vertical", desc: "Fills 9:16, centered crop",
    patch: { layout: "crop", reframe: "center", offset_x: 0.5, offset_y: 0.5, lock: false },
    match: (e) => e.layout === "crop" && e.reframe === "center" },
  { id: "speaker", label: "Speaker tracking", desc: "Face-tracked, follows who talks",
    patch: { layout: "crop", reframe: "auto", lock: false }, match: (e) => e.layout === "crop" && e.reframe === "auto" },
  { id: "overlay", label: "Gameplay + facecam overlay", desc: "Picture-in-picture cam",
    patch: { layout: "facecam_overlay" }, match: (e) => e.layout === "facecam_overlay" },
  { id: "split", label: "Gameplay + facecam split", desc: "Cam above gameplay",
    patch: { layout: "split" }, match: (e) => e.layout === "split" },
  { id: "blur", label: "Blurred background", desc: "Whole landscape frame centered",
    patch: { layout: "fit_blur" }, match: (e) => e.layout === "fit_blur" },
  { id: "manual", label: "Manual crop", desc: "Drag to position, lock it",
    patch: { layout: "crop", reframe: "manual" }, match: (e) => e.layout === "crop" && e.reframe === "manual" },
];

function ReframePanel({ edit, setE, gaming, detectedFacecam, track, trackState, srcCanvasRef, srcAspect }: {
  edit: Edit; setE: (p: Partial<Edit>) => void; gaming: boolean; detectedFacecam: Edit["facecam"];
  track: { face_ratio: number } | null; trackState: string;
  srcCanvasRef: React.RefObject<HTMLCanvasElement | null>; srcAspect: number;
}) {
  const drag = useRef<null | { mode: "move" | "resize" | "crop"; x: number; y: number; r: NonNullable<Edit["facecam"]> | null }>(null);
  const norm = (e: React.PointerEvent) => {
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    return { x: clamp((e.clientX - r.left) / r.width, 0, 1), y: clamp((e.clientY - r.top) / r.height, 0, 1) };
  };
  const onDown = (e: React.PointerEvent) => {
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    const p = norm(e);
    const f = edit.facecam;
    const fcVisible = f && (edit.layout === "split" || edit.layout === "facecam_overlay");
    if (fcVisible && Math.abs(p.x - (f.x + f.w)) < 0.03 && Math.abs(p.y - (f.y + f.h)) < 0.04) drag.current = { mode: "resize", ...p, r: { ...f } };
    else if (fcVisible && p.x >= f.x && p.x <= f.x + f.w && p.y >= f.y && p.y <= f.y + f.h) drag.current = { mode: "move", ...p, r: { ...f } };
    else if (edit.layout !== "fit_blur") { drag.current = { mode: "crop", ...p, r: null }; setE({ reframe: "manual", offset_x: p.x, offset_y: p.y }); }
  };
  const onMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const p = norm(e);
    if (d.mode === "crop") setE({ reframe: "manual", offset_x: p.x, offset_y: p.y });
    else if (d.mode === "move" && d.r) setE({ facecam: { ...d.r, x: clamp(d.r.x + p.x - d.x, 0, 1 - d.r.w), y: clamp(d.r.y + p.y - d.y, 0, 1 - d.r.h) } });
    else if (d.mode === "resize" && d.r) setE({ facecam: { ...d.r, w: clamp(d.r.w + p.x - d.x, 0.04, 1 - d.r.x), h: clamp(d.r.h + p.y - d.y, 0.04, 1 - d.r.y) } });
  };
  const needsFacecam = edit.layout === "split" || edit.layout === "facecam_overlay";
  return (
    <div className="space-y-5">
      <div>
        <Label>Output format</Label>
        <div className="grid grid-cols-3 gap-1.5">
          {([
            ["9:16", "9:16", "Reels · Shorts · TikTok"],
            ["1:1", "1:1", "Square"],
            ["16:9", "16:9", "YouTube landscape"],
          ] as const).map(([k, l, d]) => (
            <button key={k} onClick={() => setE({ aspect: k })}
              className={clsx("rounded-lg border px-2 py-2 text-left transition-colors cursor-pointer",
                edit.aspect === k ? "border-ember-500/60 bg-ember-500/8" : "border-ink-800 hover:border-ink-700")}>
              <div className="text-[13px] font-semibold">{l}{k === "9:16" && <span className="ml-1.5 text-[10px] font-medium text-ember-400">DEFAULT</span>}</div>
              <div className="mt-0.5 text-[10.5px] text-ink-500">{d}</div>
            </button>
          ))}
        </div>
      </div>
      <div>
        <Label>Layout</Label>
        <div className="grid grid-cols-2 gap-2">
          {LAYOUTS.map((L) => {
            const active = L.match(edit);
            const fcPatch = (L.patch.layout === "split" || L.patch.layout === "facecam_overlay") && !edit.facecam
              ? { facecam: detectedFacecam ?? { x: 0.7, y: 0.65, w: 0.28, h: 0.33 } } : {};
            return (
              <button key={L.id} onClick={() => setE({ ...L.patch, ...fcPatch })}
                className={clsx("rounded-lg border p-2.5 text-left transition-colors cursor-pointer",
                  active ? "border-ember-500/60 bg-ember-500/8" : "border-ink-800 hover:border-ink-700")}>
                <div className="text-[12.5px] font-medium">{L.label}</div>
                <div className="mt-0.5 text-[11px] text-ink-500">{L.desc}</div>
              </button>
            );
          })}
        </div>
      </div>
      {needsFacecam && (
        <div>
          <Label>Gameplay framing</Label>
          <Segmented value={edit.gameplay_fit ?? "fill"} onChange={(v) => setE({ gameplay_fit: v })} options={[
            { value: "fit", label: "Whole gameplay (no crop)" }, { value: "fill", label: "Fill panel (crop sides)" },
          ]} />
          <p className="mt-1.5 text-[11.5px] text-ink-500">
            {edit.gameplay_fit === "fit"
              ? "The full game frame is shown edge to edge; blurred gameplay fills the rest (no black bars). Use Zoom to enlarge it."
              : "Gameplay fills its panel; the sides of the game frame are cropped."}
          </p>
          <div className="mt-3">
            <Toggle checked={edit.hide_cam_in_gameplay !== false} onChange={(v) => setE({ hide_cam_in_gameplay: v })}
              label="Hide the original facecam inside the gameplay"
              hint="Erases the stream's built-in cam overlay from the game picture so you don't appear twice." />
          </div>
        </div>
      )}

      <div>
        <Label hint="Click or drag to position · green box = facecam">Source frame</Label>
        <div className="relative overflow-hidden rounded-lg border border-ink-800 cursor-crosshair" style={{ aspectRatio: srcAspect }}
          onPointerDown={onDown} onPointerMove={onMove} onPointerUp={() => (drag.current = null)}>
          <canvas ref={srcCanvasRef} width={368} height={Math.round(368 / srcAspect)} className="block h-full w-full" />
        </div>
      </div>

      {edit.layout !== "fit_blur" && !(needsFacecam && edit.gameplay_fit === "fit") && (
        <div>
          <Label>{needsFacecam ? "Gameplay position" : "Framing"}</Label>
          <Segmented value={edit.reframe} onChange={(r) => setE({ reframe: r, lock: false, ...(r === "center" ? { offset_x: 0.5, offset_y: 0.5 } : {}) })} options={[
            ...(edit.layout === "crop" ? [{ value: "auto" as const, label: <span className="inline-flex items-center gap-1"><ScanFace className="h-3.5 w-3.5" />Auto (faces)</span> }] : []),
            { value: "center" as const, label: "Center" }, { value: "manual" as const, label: "Manual" },
          ]} />
          {edit.layout === "crop" && edit.reframe === "auto" && (
            <p className="mt-2 text-[12px] text-ink-500">
              {trackState === "loading" ? "Detecting and tracking faces in this clip…" : trackState === "error" ? "Face tracking failed — using center." :
                track ? `Faces found in ${Math.round(track.face_ratio * 100)}% of frames. The crop follows the active speaker and holds still when nobody is visible.` : ""}
              {gaming && " In Gaming Mode the facecam region is ignored so the crop stays on gameplay."}
            </p>
          )}
          {edit.reframe === "manual" && (
            <div className="mt-3 flex items-center gap-2">
              <Button size="sm" icon={edit.lock ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />} variant={edit.lock ? "primary" : "secondary"} onClick={() => setE({ lock: !edit.lock })}>
                {edit.lock ? "Crop locked" : "Lock crop"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setE({ offset_x: 0.5, offset_y: 0.5 })}>Re-center</Button>
            </div>
          )}
        </div>
      )}
      <Slider label="Zoom" value={edit.zoom} min={1} max={2.5} step={0.05} onChange={(z) => setE({ zoom: z })} fmt={(v) => `${v.toFixed(2)}×`} />
      {edit.reframe === "manual" && edit.layout !== "fit_blur" && (
        <div className="grid grid-cols-2 gap-3">
          <Slider label="Horizontal" value={edit.offset_x} min={0} max={1} step={0.005} onChange={(x) => setE({ offset_x: x })} fmt={(v) => `${Math.round(v * 100)}%`} />
          <Slider label="Vertical" value={edit.offset_y} min={0} max={1} step={0.005} onChange={(y) => setE({ offset_y: y })} fmt={(v) => `${Math.round(v * 100)}%`} />
        </div>
      )}

      {needsFacecam && (
        <div className="space-y-3 rounded-lg border border-ink-800 p-3">
          <div className="flex items-center justify-between">
            <span className="text-[12.5px] font-medium">Facecam</span>
            {detectedFacecam ? <Badge tone="ok">auto-detected</Badge> : <Badge tone="warn">not detected — set manually</Badge>}
          </div>
          {edit.layout === "split" ? (
            <>
              <Segmented size="sm" value={edit.facecam_position === "bottom" ? "bottom" : "top"} onChange={(p) => setE({ facecam_position: p })}
                options={[{ value: "top", label: "Cam on top" }, { value: "bottom", label: "Cam on bottom" }]} />
              <Slider label="Facecam height" value={edit.split_ratio} min={0.2} max={0.6} step={0.01} onChange={(s) => setE({ split_ratio: s })} fmt={(v) => `${Math.round(v * 100)}%`} />
            </>
          ) : (
            <>
              <select className="field py-1.5" value={edit.facecam_position} onChange={(e) => setE({ facecam_position: e.target.value })}>
                <option value="top-left">Top left</option><option value="top-right">Top right</option>
                <option value="bottom-left">Bottom left</option><option value="bottom-right">Bottom right</option>
              </select>
              <Slider label="Facecam size" value={edit.facecam_size} min={0.2} max={0.7} step={0.01} onChange={(s) => setE({ facecam_size: s })} fmt={(v) => `${Math.round(v * 100)}%`} />
            </>
          )}
          {detectedFacecam && <Button size="sm" variant="ghost" icon={<RotateCcw className="h-3 w-3" />} onClick={() => setE({ facecam: detectedFacecam })}>Reset to detected</Button>}
        </div>
      )}
    </div>
  );
}

function CaptionPanel({ style, setS, setStyle, options }: { style: CaptionStyle; setS: (p: Partial<CaptionStyle>) => void; setStyle: (s: CaptionStyle) => void; options: Options }) {
  return (
    <div className="space-y-5">
      <Toggle checked={style.enabled} onChange={(v) => setS({ enabled: v, preset: style.preset })} label="Show captions" hint="Turn off for a clean video" />
      <div>
        <Label>Presets</Label>
        <div className="grid grid-cols-4 gap-2">
          {options.caption_presets.filter((p) => p.id !== "custom").map((p) => (
            <PresetTile key={p.id} style={p.style} label={p.label} active={style.preset === p.id}
              onClick={() => setStyle({ ...p.style, enabled: true, timing_offset: style.timing_offset, position_y: style.position_y })} />
          ))}
        </div>
      </div>
      <div className="grid grid-cols-[1fr_auto] gap-2">
        <div>
          <Label>Font</Label>
          <select className="field py-1.5" value={style.font_family} onChange={(e) => setS({ font_family: e.target.value })}>
            {options.fonts.map((f) => <option key={f} value={f} style={{ fontFamily: f }}>{f}</option>)}
          </select>
        </div>
        <div className="flex items-end gap-1.5 pb-0.5">
          <Button size="sm" variant={style.bold ? "primary" : "secondary"} onClick={() => setS({ bold: !style.bold })}><b>B</b></Button>
          <Button size="sm" variant={style.uppercase ? "primary" : "secondary"} onClick={() => setS({ uppercase: !style.uppercase })}>AA</Button>
        </div>
      </div>
      <Slider label="Size" value={style.font_size} min={28} max={130} step={1} onChange={(v) => setS({ font_size: v })} fmt={(v) => `${v}px`} />
      <div>
        <Label>Animation</Label>
        <Segmented size="sm" value={style.animation} onChange={(a) => setS({ animation: a })} options={[
          { value: "none", label: "None" }, { value: "highlight", label: "Highlight" }, { value: "pop", label: "Pop" },
          { value: "karaoke", label: "Karaoke" }, { value: "word", label: "Word" }, { value: "fade", label: "Fade" },
        ]} />
      </div>
      <div className="grid grid-cols-1 gap-2">
        <ColorField label="Text" value={style.text_color} onChange={(v) => setS({ text_color: v })} />
        <ColorField label="Highlight (current word)" value={style.highlight_color} onChange={(v) => setS({ highlight_color: v })} />
        {style.animation === "karaoke" && <ColorField label="Not yet spoken" value={style.unsung_color ?? "#ffffff"} onChange={(v) => setS({ unsung_color: v })} />}
        <ColorField label="Outline" value={style.outline_color} onChange={(v) => setS({ outline_color: v })} />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Slider label="Outline" value={style.outline_width} min={0} max={12} step={0.5} onChange={(v) => setS({ outline_width: v })} />
        <Slider label="Shadow" value={style.shadow} min={0} max={10} step={0.5} onChange={(v) => setS({ shadow: v })} />
      </div>
      <div>
        <Label>Background</Label>
        <Segmented size="sm" value={style.background} onChange={(b) => setS({ background: b })} options={[{ value: "none", label: "None" }, { value: "box", label: "Box" }]} />
        {style.background === "box" && (
          <div className="mt-2 grid grid-cols-[1fr_1fr] gap-3">
            <ColorField label="Box" value={style.bg_color} onChange={(v) => setS({ bg_color: v })} />
            <Slider label="Opacity" value={style.bg_opacity} min={0.1} max={1} step={0.05} onChange={(v) => setS({ bg_opacity: v })} fmt={(v) => `${Math.round(v * 100)}%`} />
          </div>
        )}
      </div>
      <Slider label="Vertical position" value={style.position_y} min={8} max={92} step={1} onChange={(v) => setS({ position_y: v })} fmt={(v) => `${v}%`} />
      <Toggle checked={style.safe_area !== false} onChange={(v) => setS({ safe_area: v, preset: style.preset })}
        label="Keep captions inside the safe area"
        hint="Stops captions from sliding under the Reels / Shorts / TikTok buttons, username and header. Line length is also limited to the safe width." />
      <div className="grid grid-cols-2 gap-3">
        <Slider label="Max characters / line" value={style.max_chars} min={8} max={40} step={1} onChange={(v) => setS({ max_chars: v })} />
        <div>
          <Label>Lines</Label>
          <Segmented size="sm" value={String(style.max_lines)} onChange={(v) => setS({ max_lines: Number(v) })} options={[{ value: "1", label: "1" }, { value: "2", label: "2" }, { value: "3", label: "3" }]} />
        </div>
      </div>
      <Slider label="Letter spacing" value={style.letter_spacing} min={0} max={8} step={0.5} onChange={(v) => setS({ letter_spacing: v })} />
    </div>
  );
}

function TranscriptPanel({ clip, onSeek, onSaved, style, setS }: { clip: ClipDetail; onSeek: (t: number) => void; onSaved: (c: ClipDetail) => void; style: CaptionStyle; setS: (p: Partial<CaptionStyle>) => void }) {
  const { toast } = useFeedback();
  const [segs, setSegs] = useState<Segment[]>(clip.segments);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  // drafts reset when the clip range or transcript changes: the parent remounts this panel via `key`
  const save = async () => {
    setBusy(true);
    try {
      const c = await api.put<ClipDetail>(`/clips/${clip.id}/transcript`, { segments: segs });
      onSaved(c);
      setDirty(false);
      toast("Transcript updated — captions refreshed");
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };
  const reset = async () => {
    const c = await api.del<ClipDetail>(`/clips/${clip.id}/transcript`);
    onSaved(c);
    toast("Transcript reset to the original transcription", "info");
  };
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <span className="text-[12.5px] text-ink-400">{segs.length} lines {clip.custom_words && <Badge tone="info" className="ml-1">edited</Badge>}</span>
        <div className="flex gap-1.5">
          {clip.custom_words && <Button size="sm" variant="ghost" icon={<RotateCcw className="h-3 w-3" />} onClick={reset}>Reset</Button>}
          <Button size="sm" variant="primary" disabled={!dirty} loading={busy} onClick={save}>Apply edits</Button>
        </div>
      </div>
      <Slider label="Caption timing offset" value={style.timing_offset} min={-1} max={1} step={0.05}
        onChange={(v) => setS({ timing_offset: v, preset: style.preset })} fmt={(v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}s`} />
      {segs.length === 0 && <p className="text-[12.5px] text-ink-500">No speech was transcribed in this clip.</p>}
      <div className="space-y-2">
        {segs.map((s, i) => (
          <div key={i} className="rounded-lg border border-ink-800 bg-ink-900 p-2">
            <div className="mb-1 flex items-center gap-1.5">
              <button className="num rounded px-1 text-[11px] text-ink-500 hover:bg-ink-800 hover:text-ember-400 cursor-pointer" onClick={() => onSeek(s.start)}>
                {fmtTime(s.start, true)}
              </button>
              <span className="text-[11px] text-ink-600">→</span>
              <TimeInput value={s.end} className="w-20 !py-0 text-[11px]" onCommit={(v) => { setSegs(segs.map((x, j) => (j === i ? { ...x, end: Math.max(x.start + 0.2, v) } : x))); setDirty(true); }} />
            </div>
            <textarea className="field min-h-[44px] resize-y py-1.5 text-[13px] leading-snug" rows={2} value={s.text}
              onChange={(e) => { setSegs(segs.map((x, j) => (j === i ? { ...x, text: e.target.value } : x))); setDirty(true); }} />
          </div>
        ))}
      </div>
      <p className="text-[11.5px] text-ink-500">Fix words, punctuation or names. If a line keeps the same number of words, the original word timing is preserved; otherwise timing is redistributed across the line.</p>
    </div>
  );
}

function DetailsPanel({ clip, onSaved }: { clip: ClipDetail; onSaved: (c: ClipDetail) => void }) {
  const { toast } = useFeedback();
  const [title, setTitle] = useState(clip.title);
  const [s, setSo] = useState(clip.social);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const c = await api.patch<ClipDetail>(`/clips/${clip.id}`, { title, social: s });
      onSaved(c);
      toast("Saved");
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };
  const copy = async (t: string) => { await copyText(t); toast("Copied"); };
  const all = `${s.shorts_title}\n\n${s.description}\n\n${s.hashtags.join(" ")}\n\nHook: ${s.hook}\nCaption: ${s.caption}`;
  const field = (label: string, value: string, set: (v: string) => void, rows = 1) => (
    <div>
      <Label hint={<button className="text-ink-500 hover:text-ember-400 cursor-pointer" onClick={() => copy(value)}><Copy className="inline h-3 w-3" /> copy</button>}>{label}</Label>
      {rows > 1 ? <textarea className="field resize-y py-1.5 text-[13px]" rows={rows} value={value} onChange={(e) => set(e.target.value)} />
        : <input className="field py-1.5 text-[13px]" value={value} onChange={(e) => set(e.target.value)} />}
    </div>
  );
  return (
    <div className="space-y-4">
      <p className="text-[12px] text-ink-500">
        Suggestions {s.source && s.source !== "local" ? `written by ${s.source}` : "generated locally from the transcript"}. Edit freely — nothing is posted anywhere.
      </p>
      {field("Clip title", title, setTitle)}
      {field("Hook (on-screen opener)", s.hook, (v) => setSo({ ...s, hook: v }), 2)}
      {field("YouTube Shorts title", s.shorts_title, (v) => setSo({ ...s, shorts_title: v }))}
      {field("Description", s.description, (v) => setSo({ ...s, description: v }), 3)}
      {field("Hashtags", s.hashtags.join(" "), (v) => setSo({ ...s, hashtags: v.split(/\s+/).filter(Boolean) }))}
      {field("Social caption", s.caption, (v) => setSo({ ...s, caption: v }), 3)}
      <div className="flex gap-2">
        <Button variant="primary" loading={busy} onClick={save}>Save</Button>
        <Button icon={<Copy className="h-3.5 w-3.5" />} onClick={() => copy(all)}>Copy all</Button>
      </div>
      <div className="rounded-lg border border-ink-800 bg-ink-900 p-3 text-[12px] text-ink-400">
        <div className="mb-1 font-medium text-ink-300">Why this moment</div>
        {clip.reason}
      </div>
    </div>
  );
}

function ExportPanel({ clip, appSettings, nvenc, aspect, onExportsChanged, confirm, toast, saveState }: {
  clip: ClipDetail; appSettings: AppSettings | null; nvenc: boolean; aspect: string; onExportsChanged: () => void;
  confirm: ReturnType<typeof useFeedback>["confirm"]; toast: ReturnType<typeof useFeedback>["toast"]; saveState: string;
}) {
  const [opts, setOpts] = useState<ExportOpts>(() => defaultExportOpts(appSettings, presetForAspect(aspect)));
  const { data: jobs, reload } = useApi<Job[]>(`/jobs?limit=60`, (d) => (d?.some((j) => j.clip_id === clip.id && isActive(j.status)) ? 1000 : 4000));
  const mine = useMemo(() => (jobs ?? []).filter((j) => j.clip_id === clip.id), [jobs, clip.id]);
  const activeExport = mine.find((j) => isActive(j.status) && !j.payload.preview);
  const activePreview = mine.find((j) => isActive(j.status) && j.payload.preview);
  // Refresh the export list / preview when a job that was running finishes.
  const prevActive = useRef<Set<string>>(new Set());
  useEffect(() => {
    const finished = [...prevActive.current].some((id) => mine.find((j) => j.id === id && j.status === "completed"));
    prevActive.current = new Set(mine.filter((j) => isActive(j.status)).map((j) => j.id));
    if (finished) onExportsChanged();
  }, [mine, onExportsChanged]);
  const failed = mine.find((j) => j.status === "failed");

  const doExport = async (extra: Record<string, unknown> = {}) => {
    try {
      await api.post(`/clips/${clip.id}/export`, { options: toApiOpts(opts, !!extra.overwrite), keep_both: !!extra.keep_both });
      toast("Export started");
      reload();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        const d = e.data as { filename: string; folder: string };
        const r = await confirm({
          title: "File already exists",
          body: <>“{d.filename}” already exists in <span className="font-mono text-[12px]">{d.folder}</span>. Save a new copy with a numbered suffix?</>,
          confirm: "Keep both",
        });
        if (r === "confirm") doExport({ keep_both: true });
      } else toast((e as Error).message, "bad");
    }
  };
  const preview = async () => {
    try { await api.post(`/clips/${clip.id}/preview`); reload(); } catch (e) { toast((e as Error).message, "bad"); }
  };
  return (
    <div className="space-y-5">
      <ExportOptionsForm value={opts} onChange={setOpts} single nvenc={nvenc} />
      {saveState !== "saved" && <p className="text-[12px] text-warn">Waiting for your latest edits to save…</p>}
      <div className="flex gap-2">
        <Button variant="primary" size="lg" className="flex-1" icon={<Download className="h-4 w-4" />} disabled={!!activeExport || saveState !== "saved"} onClick={() => doExport()}>
          Export MP4
        </Button>
        <Button size="lg" icon={<Clapperboard className="h-4 w-4" />} disabled={!!activePreview || saveState !== "saved"} onClick={preview} title="Render a fast 540p preview with FFmpeg — exactly what the export will look like">
          Preview
        </Button>
      </div>
      {[activeExport, activePreview].filter(Boolean).map((j) => (
        <div key={j!.id} className="rounded-lg border border-ink-800 bg-ink-900 p-3">
          <div className="flex justify-between text-[12.5px]"><span>{j!.payload.preview ? "Rendering preview" : "Exporting"}</span><span className="num">{Math.round(j!.progress * 100)}%</span></div>
          <Progress value={j!.progress} className="mt-2" />
          <div className="mt-1.5 truncate text-[11.5px] text-ink-500">{j!.operation}</div>
        </div>
      ))}
      {failed && !activeExport && <ErrorNote>Last render failed: {failed.error?.split("\n\n")[0]}</ErrorNote>}

      {clip.has_preview && (
        <div>
          <Label>Rendered preview (FFmpeg output)</Label>
          <video key={clip.preview_mtime ?? 0} src={mediaUrl(`/clips/${clip.id}/media/preview`, clip.preview_mtime)} controls className="mx-auto max-h-96 rounded-lg bg-black" />
        </div>
      )}

      <div>
        <Label>Exports of this clip</Label>
        {clip.exports.length === 0 ? <p className="text-[12.5px] text-ink-500">Not exported yet.</p> : (
          <div className="space-y-2">
            {clip.exports.map((x) => (
              <div key={x.id} className="flex items-center gap-2 rounded-lg border border-ink-800 bg-ink-900 px-3 py-2">
                <Film className="h-4 w-4 shrink-0 text-ink-500" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[12.5px]">{x.filename}</div>
                  <div className="num text-[11px] text-ink-500">{fmtBytes(x.file_size)} · {String(x.settings.aspect ?? "")} · {String(x.settings.resolution ?? "")}p{x.exists ? "" : " · file missing"}</div>
                </div>
                {x.exists && (
                  <>
                    <a href={mediaUrl(`/exports/${x.id}/file?download=true`)} title="Download"><Button size="icon" variant="ghost"><Download className="h-3.5 w-3.5" /></Button></a>
                    <Button size="icon" variant="ghost" title="Show in Explorer" onClick={() => api.post(`/exports/${x.id}/reveal`)}><FolderOpen className="h-3.5 w-3.5" /></Button>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
