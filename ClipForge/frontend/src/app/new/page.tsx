"use client";
import clsx from "clsx";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { MonitorPlay, Upload, Radio, Link2, FileVideo, CheckCircle2, ArrowRight, HardDrive, Info, X } from "lucide-react";
import { Page } from "@/components/shell";
import { Button, Card, ErrorNote, Label, PageHeader, Progress, Segmented } from "@/components/ui";
import { Preferences } from "@/components/preferences";
import { PresetTile } from "@/lib/captions";
import { api, API_URL, type Options, type Project, type ProjectSettings } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtBytes, fmtDuration } from "@/lib/format";
import { useFeedback } from "@/components/feedback";
import { AutopilotStart } from "@/components/autopilot-start";
import { ModeCompare } from "@/components/mode-compare";

type Method = "url" | "upload" | "live";
interface UrlMeta { url: string; title: string; duration: number | null; thumbnail: string | null; uploader: string | null; source: string; was_live: boolean; max_height: number | null }
interface FileInfo { duration: number; width: number; height: number; size: number; vcodec: string | null; fps: number | null; has_audio: boolean }
interface UploadState { name: string; size: number; progress: number; uploadId?: string; info?: FileInfo; error?: string; xhr?: XMLHttpRequest }
interface PathState { path: string; info?: FileInfo & { name: string; path: string }; error?: string; loading?: boolean }

const ACCEPT = ".mp4,.mov,.mkv,.webm,.avi,.m4v,.flv,.ts,.mts,.m2ts,.wmv,.mpg,.mpeg,.3gp,.ogv";

function MethodCard({ id, active, icon, title, desc, onClick }: { id: string; active: boolean; icon: React.ReactNode; title: string; desc: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      data-method={id}
      className={clsx(
        "flex flex-1 items-start gap-3 rounded-xl border p-4 text-left transition-colors cursor-pointer",
        active ? "border-ember-500/60 bg-ember-500/6" : "border-ink-800 bg-ink-900 hover:border-ink-700",
      )}
    >
      <div className={clsx("rounded-lg p-2", active ? "bg-ember-500/15 text-ember-400" : "bg-ink-850 text-ink-400")}>{icon}</div>
      <div>
        <div className="text-[14px] font-medium">{title}</div>
        <div className="mt-0.5 text-[12.5px] text-ink-400">{desc}</div>
      </div>
    </button>
  );
}

function InfoRow({ info }: { info: FileInfo }) {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-[12.5px] text-ink-400">
      <span><span className="text-ink-500">Duration</span> <span className="num text-ink-200">{fmtDuration(info.duration)}</span></span>
      <span><span className="text-ink-500">Resolution</span> <span className="num text-ink-200">{info.width}×{info.height}</span></span>
      {info.fps ? <span><span className="text-ink-500">FPS</span> <span className="num text-ink-200">{info.fps.toFixed(0)}</span></span> : null}
      <span><span className="text-ink-500">Size</span> <span className="num text-ink-200">{fmtBytes(info.size)}</span></span>
      <span><span className="text-ink-500">Codec</span> <span className="text-ink-200">{info.vcodec}</span></span>
      {!info.has_audio && <span className="text-warn">No audio track</span>}
    </div>
  );
}

export default function NewProject() {
  const router = useRouter();
  const { toast } = useFeedback();
  const { data: options } = useApi<Options>("/options");
  const [method, setMethod] = useState<Method>("url");
  const [liveMode, setLiveMode] = useState<"path" | "url" | "upload">("path");
  const [url, setUrl] = useState("");
  const [urlMeta, setUrlMeta] = useState<UrlMeta | null>(null);
  const [urlErr, setUrlErr] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [upload, setUpload] = useState<UploadState | null>(null);
  const [pathState, setPathState] = useState<PathState>({ path: "" });
  const [drag, setDrag] = useState(false);
  const [name, setName] = useState("");
  const [settings, setSettings] = useState<ProjectSettings | null>(null);
  const [preset, setPreset] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const prefs: ProjectSettings | null = settings ?? options?.default_project_settings ?? null;
  const effectiveMethod: "url" | "upload" | "path" =
    method === "url" ? "url" : method === "upload" ? "upload" : liveMode === "url" ? "url" : liveMode === "upload" ? "upload" : "path";

  const checkUrl = async () => {
    setChecking(true);
    setUrlErr(null);
    setUrlMeta(null);
    try {
      const m = await api.post<UrlMeta>("/sources/inspect", { url });
      setUrlMeta(m);
      if (!name) setName(m.title);
    } catch (e) {
      setUrlErr((e as Error).message);
    } finally {
      setChecking(false);
    }
  };

  const startUpload = (file: File) => {
    const id = Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
    const xhr = new XMLHttpRequest();
    const st: UploadState = { name: file.name, size: file.size, progress: 0, xhr };
    setUpload(st);
    if (!name) setName(file.name.replace(/\.[^.]+$/, ""));
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) setUpload((u) => (u ? { ...u, progress: e.loaded / e.total } : u));
    };
    xhr.onload = () => {
      let data: { detail?: string } & Partial<FileInfo> & { upload_id?: string } = {};
      try { data = JSON.parse(xhr.responseText); } catch { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300) {
        setUpload((u) => (u ? { ...u, progress: 1, uploadId: data.upload_id, info: data as FileInfo } : u));
      } else {
        setUpload((u) => (u ? { ...u, error: data.detail || `Upload failed (${xhr.status})` } : u));
      }
    };
    xhr.onerror = () => setUpload((u) => (u ? { ...u, error: "Upload failed — is the backend running?" } : u));
    xhr.open("PUT", `${API_URL}/api/uploads/${id}?filename=${encodeURIComponent(file.name)}`);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.send(file);
  };

  const probePath = async () => {
    setPathState((s) => ({ ...s, loading: true, error: undefined, info: undefined }));
    try {
      const info = await api.post<FileInfo & { name: string; path: string }>("/sources/probe-path", { path: pathState.path });
      setPathState((s) => ({ ...s, info, loading: false }));
      if (!name) setName(info.name);
    } catch (e) {
      setPathState((s) => ({ ...s, error: (e as Error).message, loading: false }));
    }
  };

  const ready =
    (effectiveMethod === "url" && !!urlMeta) ||
    (effectiveMethod === "upload" && !!upload?.uploadId) ||
    (effectiveMethod === "path" && !!pathState.info);

  const create = async () => {
    if (!prefs) return;
    setCreating(true);
    try {
      const source =
        effectiveMethod === "url" ? { type: "url", url: urlMeta!.url, meta: urlMeta }
        : effectiveMethod === "upload" ? { type: "upload", upload_id: upload!.uploadId }
        : { type: "path", path: pathState.info!.path, copy: false };
      const style = preset ? options?.caption_presets.find((p) => p.id === preset)?.style : undefined;
      const p = await api.post<Project>("/projects", {
        name, source, source_type: method === "live" ? "livestream" : method === "url" ? "youtube" : "local",
        settings: prefs, caption_style: style ?? { preset: prefs.gaming_mode ? "gaming" : "bold_highlight" },
      });
      toast("Project created — processing started");
      router.push(`/projects/${p.id}`);
    } catch (e) {
      toast((e as Error).message, "bad");
      setCreating(false);
    }
  };

  const activePreset = preset ?? (prefs?.gaming_mode ? "gaming" : "bold_highlight");

  return (
    <Page>
      <PageHeader title="New project" subtitle="Import a video, tell ClipScout AI what you want, and let it find the clips." />
      <div className="mb-3"><AutopilotStart /></div>
      <div className="mb-6"><ModeCompare /></div>
      <div className="mb-3 text-[13px] font-medium text-ink-300">New Project: set everything up yourself and review the clips before exporting</div>
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          {/* Step 1 */}
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2 text-[13px] font-semibold"><span className="num text-ember-500">01</span> Source video</div>
            <div className="flex flex-col gap-2.5 md:flex-row">
              <MethodCard id="url" active={method === "url"} onClick={() => setMethod("url")} icon={<MonitorPlay className="h-5 w-5" />} title="YouTube / URL" desc="Paste a link to a video you own or may use" />
              <MethodCard id="upload" active={method === "upload"} onClick={() => setMethod("upload")} icon={<Upload className="h-5 w-5" />} title="Local video" desc="MP4, MOV, MKV, WEBM, AVI…" />
              <MethodCard id="live" active={method === "live"} onClick={() => setMethod("live")} icon={<Radio className="h-5 w-5" />} title="Livestream recording" desc="1–8 hour streams & VODs" />
            </div>

            <div className="mt-5">
              {method === "live" && (
                <div className="mb-4 space-y-3">
                  <Segmented value={liveMode} onChange={setLiveMode} options={[
                    { value: "path", label: "Recording on this PC" },
                    { value: "url", label: "VOD link" },
                    { value: "upload", label: "Upload file" },
                  ]} />
                  <p className="flex items-start gap-2 text-[12.5px] text-ink-400">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    Long recordings are processed in chunks from disk — they are never loaded into memory. Using the file
                    in place (no copy) is the fastest option for multi-GB recordings. Only finished streams can be imported.
                  </p>
                </div>
              )}

              {effectiveMethod === "url" && (
                <div className="space-y-3">
                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <Link2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
                      <input className="field pl-9" placeholder="https://www.youtube.com/watch?v=…" value={url}
                        onChange={(e) => { setUrl(e.target.value); setUrlMeta(null); setUrlErr(null); }}
                        onKeyDown={(e) => e.key === "Enter" && url && checkUrl()} />
                    </div>
                    <Button onClick={checkUrl} loading={checking} disabled={!url.trim()}>Check link</Button>
                  </div>
                  {urlErr && <ErrorNote>{urlErr}</ErrorNote>}
                  {urlErr && /live or upcoming/i.test(urlErr) && (
                    <p className="flex items-center gap-1.5 text-[12.5px] text-ink-300"><Radio className="h-3.5 w-3.5 text-bad" />
                      This stream is still live. Paste the same link into <b>Autopilot</b> above to clip it while it streams.</p>
                  )}
                  {urlMeta && (
                    <div className="flex gap-4 rounded-lg border border-ink-800 bg-ink-925 p-3 animate-in">
                      {urlMeta.thumbnail && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={urlMeta.thumbnail} alt="" referrerPolicy="no-referrer" className="h-20 w-36 shrink-0 rounded-md object-cover" />
                      )}
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 text-[12px] text-ok"><CheckCircle2 className="h-3.5 w-3.5" />Ready to import</div>
                        <div className="mt-1 truncate text-[14px] font-medium">{urlMeta.title}</div>
                        <div className="mt-1 text-[12.5px] text-ink-400">
                          {urlMeta.source} · {urlMeta.uploader ?? "unknown"} · <span className="num">{fmtDuration(urlMeta.duration)}</span>
                          {urlMeta.max_height ? ` · up to ${Math.min(urlMeta.max_height, 1080)}p` : ""}
                          {urlMeta.was_live ? " · stream recording" : ""}
                        </div>
                      </div>
                    </div>
                  )}
                  <p className="text-[12px] text-ink-500">
                    Uses yt-dlp without logins or cookies. Only import content you own or are authorized to use; DRM-protected,
                    private and live-in-progress videos are refused.
                  </p>
                </div>
              )}

              {effectiveMethod === "upload" && (
                <div>
                  {!upload ? (
                    <div
                      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                      onDragLeave={() => setDrag(false)}
                      onDrop={(e) => {
                        e.preventDefault();
                        setDrag(false);
                        const f = e.dataTransfer.files[0];
                        if (f) startUpload(f);
                      }}
                      onClick={() => fileRef.current?.click()}
                      className={clsx(
                        "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
                        drag ? "border-ember-500 bg-ember-500/6" : "border-ink-700 hover:border-ink-600 bg-ink-925",
                      )}
                    >
                      <FileVideo className="h-8 w-8 text-ink-500" />
                      <div className="mt-3 text-[14px] font-medium">Drop a video here or click to browse</div>
                      <div className="mt-1 text-[12.5px] text-ink-500">MP4 · MOV · MKV · WEBM · AVI · and other FFmpeg formats</div>
                      <input ref={fileRef} type="file" accept={ACCEPT} className="hidden"
                        onChange={(e) => e.target.files?.[0] && startUpload(e.target.files[0])} />
                    </div>
                  ) : (
                    <div className="rounded-lg border border-ink-800 bg-ink-925 p-4">
                      <div className="flex items-center gap-3">
                        <FileVideo className="h-5 w-5 text-ink-400" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[13.5px] font-medium">{upload.name}</div>
                          <div className="num text-[12px] text-ink-500">{fmtBytes(upload.size)}</div>
                        </div>
                        <Button size="icon" variant="ghost" onClick={() => { upload.xhr?.abort(); setUpload(null); }} title="Remove">
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                      {!upload.info && !upload.error && (
                        <div className="mt-3">
                          <Progress value={upload.progress} />
                          <div className="num mt-1.5 text-[12px] text-ink-400">
                            {upload.progress < 1 ? `Copying into project… ${Math.round(upload.progress * 100)}%` : "Reading video…"}
                          </div>
                        </div>
                      )}
                      {upload.error && <div className="mt-3"><ErrorNote>{upload.error}</ErrorNote></div>}
                      {upload.info && <div className="mt-3"><InfoRow info={upload.info} /></div>}
                    </div>
                  )}
                  <p className="mt-3 text-[12px] text-ink-500">
                    Very large file? Use <button className="text-ember-400 hover:underline cursor-pointer" onClick={() => { setMethod("live"); setLiveMode("path"); }}>
                    file on this PC</button> instead — it is used in place without copying.
                  </p>
                </div>
              )}

              {effectiveMethod === "path" && (
                <div className="space-y-3">
                  <div className="flex gap-2">
                    <div className="relative flex-1">
                      <HardDrive className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
                      <input className="field pl-9 font-mono text-[12.5px]" placeholder="D:\Recordings\stream-2026-11-18.mkv"
                        value={pathState.path} onChange={(e) => setPathState({ path: e.target.value })}
                        onKeyDown={(e) => e.key === "Enter" && pathState.path && probePath()} />
                    </div>
                    <Button onClick={probePath} loading={pathState.loading} disabled={!pathState.path.trim()}>Check file</Button>
                  </div>
                  <p className="text-[12px] text-ink-500">Tip: in File Explorer, Shift + right-click the file → “Copy as path”, then paste here.</p>
                  {pathState.error && <ErrorNote>{pathState.error}</ErrorNote>}
                  {pathState.info && (
                    <div className="rounded-lg border border-ink-800 bg-ink-925 p-3 animate-in">
                      <div className="flex items-center gap-1.5 text-[12px] text-ok"><CheckCircle2 className="h-3.5 w-3.5" />Found — will be used in place (not copied or modified)</div>
                      <div className="mt-1.5 truncate text-[13.5px] font-medium">{pathState.info.name}</div>
                      <div className="mt-1.5"><InfoRow info={pathState.info} /></div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </Card>

          {/* Step 2 */}
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2 text-[13px] font-semibold"><span className="num text-ember-500">02</span> Clip preferences</div>
            <div className="mb-6 max-w-md">
              <Label>Project name</Label>
              <input className="field" value={name} onChange={(e) => setName(e.target.value)} placeholder="Defaults to the video title" />
            </div>
            {prefs ? <Preferences value={prefs} onChange={setSettings} /> : null}
          </Card>

          {/* Step 3 */}
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2 text-[13px] font-semibold"><span className="num text-ember-500">03</span> Caption style <span className="font-normal text-ink-500">— you can change it per clip later</span></div>
            <div className="grid grid-cols-4 gap-3 sm:grid-cols-7">
              {options?.caption_presets.filter((p) => p.id !== "custom").map((p) => (
                <PresetTile key={p.id} style={p.style} label={p.label} active={activePreset === p.id} onClick={() => setPreset(p.id)} />
              ))}
            </div>
          </Card>
        </div>

        <div>
          <Card className="sticky top-7 p-5">
            <div className="text-[13px] font-semibold">Summary</div>
            <dl className="mt-3 space-y-2 text-[12.5px]">
              <div className="flex justify-between gap-3"><dt className="text-ink-500">Source</dt><dd className="truncate text-right text-ink-200">
                {effectiveMethod === "url" ? urlMeta?.title ?? "—" : effectiveMethod === "upload" ? upload?.name ?? "—" : pathState.info?.name ?? "—"}
              </dd></div>
              <div className="flex justify-between"><dt className="text-ink-500">Mode</dt><dd className="text-ink-200">{prefs?.gaming_mode ? "Gaming" : prefs?.style}</dd></div>
              <div className="flex justify-between"><dt className="text-ink-500">Clip length</dt><dd className="num text-ink-200">{prefs?.min_duration}–{prefs?.max_duration}s</dd></div>
              <div className="flex justify-between"><dt className="text-ink-500">Clips</dt><dd className="text-ink-200">{prefs?.clip_count ?? `auto (${prefs?.density})`}</dd></div>
              <div className="flex justify-between"><dt className="text-ink-500">Captions</dt><dd className="text-ink-200">{options?.caption_presets.find((p) => p.id === activePreset)?.label}</dd></div>
            </dl>
            <Button variant="primary" size="lg" className="mt-5 w-full" disabled={!ready || !prefs} loading={creating}
              onClick={create} icon={<ArrowRight className="h-4 w-4" />}>
              Start AI analysis
            </Button>
            {!ready && <p className="mt-2.5 text-center text-[12px] text-ink-500">Choose a source video first</p>}
            <p className="mt-4 border-t border-ink-800 pt-4 text-[11.5px] leading-relaxed text-ink-500">
              Transcription and analysis run locally with faster-whisper on your GPU/CPU. Nothing is uploaded unless you
              enable an online AI provider in Settings.
            </p>
          </Card>
        </div>
      </div>
    </Page>
  );
}
