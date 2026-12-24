"use client";
import { DesktopSettings } from "@/components/desktop-settings";
import clsx from "clsx";
import { useEffect, useState } from "react";
import { Cpu, RefreshCw, ShieldCheck, Sparkles, Mic, Film, HardDrive, CheckCircle2, XCircle, AlertTriangle } from "lucide-react";
import { Page } from "@/components/shell";
import { Badge, Button, Card, ErrorNote, Label, PageHeader, Segmented, Spinner, Toggle } from "@/components/ui";
import { useFeedback } from "@/components/feedback";
import { api, type AppSettings, type Options, type Stats, type SystemInfo } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtBytes } from "@/lib/format";

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-ink-850 py-2 text-[13px] last:border-0">
      <span className="text-ink-400">{k}</span>
      <span className="min-w-0 truncate text-right">{v}</span>
    </div>
  );
}

function Yes({ ok, children }: { ok: boolean; children?: React.ReactNode }) {
  return (
    <span className={clsx("inline-flex items-center gap-1", ok ? "text-ok" : "text-ink-500")}>
      {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}{children}
    </span>
  );
}

function Section({ icon: Icon, title, children, desc }: { icon: typeof Cpu; title: string; desc?: string; children: React.ReactNode }) {
  return (
    <Card className="p-5">
      <div className="mb-4 flex items-start gap-3">
        <Icon className="mt-0.5 h-4.5 w-4.5 text-ember-500" />
        <div>
          <h2 className="text-[14.5px] font-semibold">{title}</h2>
          {desc && <p className="mt-0.5 text-[12.5px] text-ink-400">{desc}</p>}
        </div>
      </div>
      {children}
    </Card>
  );
}

export default function SettingsPage() {
  const { toast } = useFeedback();
  const sysQ = useApi<SystemInfo>("/system");
  const { data: options } = useApi<Options>("/options");
  const { data: stats } = useApi<Stats>("/stats");
  const [s, setS] = useState<AppSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; error?: string; sample?: { title?: string; overall?: number } } | null>(null);
  const [redetecting, setRedetecting] = useState(false);

  useEffect(() => { api.get<AppSettings>("/settings").then(setS).catch((e) => toast((e as Error).message, "bad")); }, [toast]);

  const save = async (patch?: Partial<AppSettings>) => {
    if (!s) return;
    setSaving(true);
    try {
      const r = await api.put<AppSettings>("/settings", patch ?? s);
      setS(r);
      toast("Settings saved");
    } catch (e) { toast((e as Error).message, "bad"); } finally { setSaving(false); }
  };
  const test = async () => {
    await save();
    setTesting(true);
    setTestResult(null);
    try { setTestResult(await api.post("/settings/ai/test")); } finally { setTesting(false); }
  };
  const sys = sysQ.data;
  const T = s?.transcription, A = s?.ai, E = s?.export;
  const setT = (p: Partial<AppSettings["transcription"]>) => s && setS({ ...s, transcription: { ...s.transcription, ...p } });
  const setA = (p: Partial<AppSettings["ai"]>) => s && setS({ ...s, ai: { ...s.ai, ...p } });
  const setX = (p: Partial<AppSettings["export"]>) => s && setS({ ...s, export: { ...s.export, ...p } });

  return (
    <Page>
      <PageHeader title="Settings" subtitle="Everything is stored locally in the data folder of this app."
        actions={<Button variant="primary" loading={saving} disabled={!s} onClick={() => save()}>Save settings</Button>} />
      <DesktopSettings />
      <div className="grid gap-5 lg:grid-cols-2">
        <Section icon={Cpu} title="Hardware" desc="Detected at startup. GPU features are verified with real test runs, not assumed.">
          {!sys ? <Spinner /> : (
            <>
              <Row k="Operating system" v={`${sys.os.system} ${sys.os.release} (${sys.os.machine})`} />
              <Row k="CPU" v={`${sys.cpu.name} · ${sys.cpu.physical_cores}C/${sys.cpu.logical_cores}T`} />
              <Row k="Memory" v={`${sys.ram.total_gb} GB (${sys.ram.available_gb} GB free)`} />
              <Row k="GPU" v={sys.gpu_names.join(", ") || "none detected"} />
              {sys.gpus[0] && <Row k="NVIDIA driver / VRAM" v={`${sys.gpus[0].driver} · ${sys.gpus[0].memory_mb} MB · sm_${sys.gpus[0].compute_capability.replace(".", "")}`} />}
              <Row k="CUDA (CTranslate2)" v={<Yes ok={sys.cuda.available}>{sys.cuda.available ? `${sys.cuda.devices} device · ${sys.cuda.ctranslate2}` : sys.cuda.error ?? "not available"}</Yes>} />
              <Row k="Speech model in use" v={sys.runtime.whisper_device ? <Yes ok>{sys.runtime.whisper_model} on {sys.runtime.whisper_device} ({sys.runtime.whisper_compute_type})</Yes> : <span className="text-ink-500">loads on first transcription</span>} />
              <Row k="FFmpeg" v={sys.ffmpeg.path ? <Yes ok>{sys.ffmpeg.version}</Yes> : <span className="text-bad">missing — install FFmpeg</span>} />
              <Row k="FFprobe" v={<Yes ok={!!sys.ffprobe.path}>{sys.ffprobe.version ?? "missing"}</Yes>} />
              <Row k="Video encoders" v={
                <span className="flex flex-wrap justify-end gap-1.5">
                  {Object.entries(sys.encoders).map(([k, ok]) => <Badge key={k} tone={ok ? "ok" : "neutral"}>{k}{ok ? "" : " ✕"}</Badge>)}
                </span>} />
              <Row k="Free disk space" v={`${sys.disk.free_gb} GB of ${sys.disk.total_gb} GB`} />
              <Row k="Recommended" v={`${sys.recommended.whisper_model} · ${sys.recommended.whisper_device}/${sys.recommended.whisper_compute_type} · ${sys.recommended.video_encoder}`} />
              {sys.runtime.whisper_error && <div className="mt-3 flex items-start gap-2 text-[12px] text-warn"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />GPU fallback happened: {sys.runtime.whisper_error}</div>}
              <Button className="mt-4" size="sm" loading={redetecting} icon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={async () => { setRedetecting(true); try { sysQ.setData(await api.post("/system/redetect")); } finally { setRedetecting(false); } }}>
                Re-detect hardware
              </Button>
            </>
          )}
        </Section>

        <Section icon={Mic} title="Transcription" desc="faster-whisper (CTranslate2). Models are downloaded once from Hugging Face and cached locally.">
          {!T || !options ? <Spinner /> : (
            <div className="space-y-4">
              <div>
                <Label hint={sys ? `auto = ${sys.recommended.whisper_model}` : undefined}>Model</Label>
                <select className="field" value={T.model} onChange={(e) => setT({ model: e.target.value })}>
                  {options.whisper_models.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
                <p className="mt-1.5 text-[12px] text-ink-500">large-v3-turbo: best speed/accuracy on GPU · small: good on CPU · large-v3: most accurate, slowest.</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label>Device</Label>
                  <Segmented size="sm" value={T.device} onChange={(v) => setT({ device: v })} options={[{ value: "auto", label: "Auto" }, { value: "cuda", label: "GPU" }, { value: "cpu", label: "CPU" }]} />
                </div>
                <div>
                  <Label>Precision</Label>
                  <select className="field py-1.5" value={T.compute_type} onChange={(e) => setT({ compute_type: e.target.value })}>
                    {["auto", "float16", "int8_float16", "int8", "float32"].map((c) => <option key={c}>{c}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label>Beam size</Label>
                  <input type="number" min={1} max={10} className="field num py-1.5" value={T.beam_size} onChange={(e) => setT({ beam_size: Number(e.target.value) })} />
                </div>
                <div className="pt-6"><Toggle checked={T.vad_filter} onChange={(v) => setT({ vad_filter: v })} label="Skip silence (VAD)" /></div>
              </div>
              <p className="text-[12px] text-ink-500">If the GPU fails at runtime, ClipScout AI automatically falls back float16 → int8_float16 → int8 → CPU and shows it above.</p>
            </div>
          )}
        </Section>

        <Section icon={Sparkles} title="AI analysis (optional)" desc="The local engine always works on its own. An AI model can additionally re-rank the top candidates and write titles.">
          {!A ? <Spinner /> : (
            <div className="space-y-4">
              <Segmented value={A.provider} onChange={(v) => { setA({ provider: v }); setTestResult(null); }} options={[
                { value: "none", label: "Local only" }, { value: "ollama", label: "Ollama (local)" },
                { value: "anthropic", label: "Claude API" }, { value: "openai", label: "OpenAI-compatible" },
              ]} />
              {A.provider === "none" && <p className="text-[12.5px] text-ink-400">Clip detection uses transcription, sentence structure, audio energy, silence, scene changes and motion — fully offline.</p>}
              {A.provider === "ollama" && (
                <div className="grid grid-cols-2 gap-3">
                  <div><Label>Ollama URL</Label><input className="field py-1.5" value={A.ollama_url} onChange={(e) => setA({ ollama_url: e.target.value })} /></div>
                  <div><Label>Model</Label><input className="field py-1.5" value={A.ollama_model} onChange={(e) => setA({ ollama_model: e.target.value })} placeholder="llama3.1:8b" /></div>
                  <p className="col-span-2 text-[12px] text-ink-500">Runs on this computer — transcripts never leave your PC. Install Ollama and pull a model first (e.g. <code>ollama pull llama3.1:8b</code>).</p>
                </div>
              )}
              {A.provider === "anthropic" && (
                <div className="space-y-3">
                  <div><Label>Model</Label>
                    <select className="field py-1.5" value={A.anthropic_model} onChange={(e) => setA({ anthropic_model: e.target.value })}>
                      <option value="claude-opus-5-5">Claude Opus 5.5 (best quality)</option>
                      <option value="claude-sonnet-5-5">Claude Sonnet 5.5</option>
                      <option value="claude-haiku-5-5">Claude Haiku 5.5 (lowest cost)</option>
                    </select>
                  </div>
                  <div><Label hint={A.anthropic_api_key_set ? `saved ${A.anthropic_api_key}` : "not set"}>API key</Label>
                    <input type="password" className="field py-1.5" placeholder={A.anthropic_api_key_set ? "•••• (unchanged)" : "sk-ant-…"} onChange={(e) => setA({ anthropic_api_key: e.target.value })} />
                  </div>
                </div>
              )}
              {A.provider === "openai" && (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-3">
                    <div><Label>Base URL</Label><input className="field py-1.5" value={A.openai_base_url} onChange={(e) => setA({ openai_base_url: e.target.value })} /></div>
                    <div><Label>Model</Label><input className="field py-1.5" value={A.openai_model} onChange={(e) => setA({ openai_model: e.target.value })} /></div>
                  </div>
                  <div><Label hint={A.openai_api_key_set ? `saved ${A.openai_api_key}` : "not set"}>API key</Label>
                    <input type="password" className="field py-1.5" placeholder={A.openai_api_key_set ? "•••• (unchanged)" : "sk-…"} onChange={(e) => setA({ openai_api_key: e.target.value })} />
                  </div>
                </div>
              )}
              {(A.provider === "anthropic" || A.provider === "openai") && (
                <div className="flex items-start gap-2 rounded-lg border border-warn/30 bg-warn/8 px-3 py-2.5 text-[12.5px] text-warn">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>When enabled, the <b>transcript text</b> of the top candidate moments (never video or audio) is sent to this online service during analysis. API keys are stored only in the local settings file and never sent to the browser.</span>
                </div>
              )}
              {A.provider !== "none" && (
                <div className="flex items-center gap-3">
                  <Button size="sm" loading={testing} onClick={test}>Save & test connection</Button>
                  {testResult && (testResult.ok
                    ? <span className="text-[12.5px] text-ok">Connected — sample title: “{testResult.sample?.title}”</span>
                    : <span className="text-[12.5px] text-bad">{testResult.error ?? "No result"}</span>)}
                </div>
              )}
              {A.provider !== "none" && (
                <div className="max-w-[200px]"><Label>Candidates sent for review</Label>
                  <input type="number" min={5} max={80} className="field num py-1.5" value={A.max_candidates} onChange={(e) => setA({ max_candidates: Number(e.target.value) })} />
                </div>
              )}
            </div>
          )}
        </Section>

        <Section icon={Film} title="Export defaults" desc="Used when exporting; every export can override them.">
          {!E ? <Spinner /> : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div><Label>Resolution</Label><Segmented size="sm" value={E.resolution} onChange={(v) => setX({ resolution: v })} options={[{ value: "1080", label: "1080p" }, { value: "720", label: "720p" }, { value: "480", label: "480p" }]} /></div>
                <div><Label>Quality</Label><Segmented size="sm" value={E.quality} onChange={(v) => setX({ quality: v })} options={[{ value: "high", label: "High" }, { value: "balanced", label: "Balanced" }, { value: "small", label: "Small" }]} /></div>
              </div>
              <div><Label>Encoder</Label><Segmented size="sm" value={E.encoder} onChange={(v) => setX({ encoder: v })} options={[{ value: "auto", label: "Auto (GPU if available)" }, { value: "nvenc", label: "NVENC" }, { value: "x264", label: "CPU x264" }]} /></div>
              <Toggle checked={E.normalize_audio} onChange={(v) => setX({ normalize_audio: v })} label="Normalize audio loudness by default" />
            </div>
          )}
        </Section>

        <Section icon={ShieldCheck} title="Privacy" desc="ClipScout AI has no accounts, analytics or telemetry. The UI and API only listen on 127.0.0.1.">
          {!s ? <Spinner /> : (
            <div className="space-y-3">
              <Toggle checked={s.privacy.allow_model_downloads} onChange={(v) => setS({ ...s, privacy: { allow_model_downloads: v } })}
                label="Allow downloading speech models" hint="Whisper models are fetched once from Hugging Face. Turn off after the first download to stay fully offline." />
              <ul className="mt-2 space-y-1.5 text-[12.5px] text-ink-400">
                <li>• Videos, audio, transcripts and exports stay in the local data folder.</li>
                <li>• Network access only happens for: URL imports you start, model downloads, and an online AI provider if you enable one.</li>
                <li>• Next.js telemetry is disabled by the start script.</li>
              </ul>
            </div>
          )}
        </Section>

        <Section icon={HardDrive} title="Storage">
          {!stats ? <Spinner /> : (
            <>
              <Row k="Data folder" v={<span className="font-mono text-[12px]">{stats.storage.data_dir}</span>} />
              <Row k="Projects (videos, audio, analysis)" v={fmtBytes(stats.storage.projects)} />
              <Row k="Exports" v={fmtBytes(stats.storage.exports)} />
              <Row k="Models" v={fmtBytes(stats.storage.models)} />
              <Row k="Free disk space" v={fmtBytes(stats.storage.disk_free)} />
            </>
          )}
        </Section>
      </div>
      {sysQ.error && <div className="mt-4"><ErrorNote>{sysQ.error}</ErrorNote></div>}
    </Page>
  );
}
