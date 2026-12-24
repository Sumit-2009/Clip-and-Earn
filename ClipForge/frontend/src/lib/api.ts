// Typed client for the local ClipScout AI API (127.0.0.1 only).
export const desktop = process.env.NEXT_PUBLIC_API_URL === "desktop";
export const API_URL = desktop && typeof window !== "undefined"
  ? "http://127.0.0.1:" + (Number(window.location.port) + 5000)
  : (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API_URL + "/api" + path, {
      method,
      signal: AbortSignal.timeout(190000),
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "Cannot reach the ClipScout AI backend on " + API_URL + ". Is it running?");
  }
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const d = data as { detail?: unknown } | null;
    let msg = `Request failed (${res.status})`;
    if (d && typeof d === "object" && "detail" in d) {
      msg = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail);
    }
    throw new ApiError(res.status, msg, data);
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b: unknown = {}) => request<T>("POST", p, b),
  put: <T>(p: string, b: unknown = {}) => request<T>("PUT", p, b),
  patch: <T>(p: string, b: unknown = {}) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

export const mediaUrl = (path: string, bust?: number | string | null) =>
  `${API_URL}/api${path}${bust ? (path.includes("?") ? "&" : "?") + "v=" + bust : ""}`;

// ------------------------------------------------------------------ types
export type JobStatus =
  | "queued" | "importing" | "extracting_audio" | "transcribing" | "analyzing" | "finding_moments"
  | "generating_clips" | "rendering" | "completed" | "failed" | "cancelled";

export interface Job {
  id: string;
  kind: "process" | "render" | "zip" | "previews";
  name: string;
  project_id: string | null;
  clip_id: string | null;
  status: JobStatus;
  progress: number;
  operation: string;
  eta: number | null;
  payload: Record<string, unknown>;
  result: Record<string, unknown> & { path?: string; size?: number; export_id?: string };
  error: string | null;
  log?: string;
  log_tail?: string[];
  attempts: number;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
}

export interface ProjectSettings {
  min_duration: number;
  max_duration: number;
  target_duration: number;
  clip_count: number | null;
  style: string;
  gaming_mode: boolean;
  preferred_moments: string[];
  language: string;
  density: "low" | "normal" | "high";
  max_height: number;
}

export interface Rect { x: number; y: number; w: number; h: number }

export interface CaptionStyle {
  preset: string;
  enabled: boolean;
  font_family: string;
  font_size: number;
  bold: boolean;
  uppercase: boolean;
  text_color: string;
  highlight_color: string;
  unsung_color?: string;
  outline_color: string;
  outline_width: number;
  shadow: number;
  shadow_color: string;
  background: "none" | "box";
  bg_color: string;
  bg_opacity: number;
  position_y: number;
  max_chars: number;
  max_lines: number;
  animation: "none" | "highlight" | "pop" | "karaoke" | "word" | "fade";
  letter_spacing: number;
  timing_offset: number;
  safe_area: boolean;
}

export interface SafeArea { top: number; bottom: number; left: number; right: number }
export interface Platform { label: string; aspect: "9:16" | "1:1" | "16:9"; suffix: string }

export interface Analysis {
  language?: string;
  whisper_model?: string;
  whisper_device?: string;
  compute_type?: string;
  segments?: number;
  words?: number;
  sentences?: number;
  candidates?: number;
  energy_peaks?: number;
  scene_cuts?: number | null;
  silence_ratio?: number;
  faces?: { face_ratio?: number; facecam?: Rect | null; samples?: number; detector?: string };
  ai?: { used: boolean; provider: string; model: string | null; local: boolean; error?: string };
  style?: string;
  gaming?: boolean;
  timings?: Record<string, number>;
  total_seconds?: number;
  keywords?: string[];
}

export interface Project {
  id: string;
  name: string;
  source_type: "youtube" | "local" | "livestream";
  source_url: string | null;
  source_file: string | null;
  source_location: string | null;
  status: "draft" | "processing" | "ready" | "failed" | "cancelled";
  duration: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  file_size: number | null;
  meta: Record<string, unknown>;
  settings: ProjectSettings;
  caption_style: CaptionStyle;
  analysis: Analysis;
  created_at: number;
  updated_at: number;
  has_media: boolean;
  has_proxy: boolean;
  has_thumb: boolean;
  clip_count: number;
  selected_count: number;
  export_count: number;
  job: Job | null;
  clips?: Clip[];
  jobs?: Job[];
}

export interface Social {
  title: string;
  hook: string;
  shorts_title: string;
  description: string;
  hashtags: string[];
  caption: string;
  source?: string;
  edited?: boolean;
}

export interface ExportRow {
  id: string;
  project_id: string;
  clip_id: string;
  job_id: string | null;
  filename: string;
  folder: string;
  exists: boolean;
  settings: Record<string, unknown>;
  file_size: number | null;
  duration: number | null;
  created_at: number;
  project_name?: string;
  clip_title?: string;
  clip_exists?: boolean;
}

export interface Edit {
  layout: "crop" | "fit_blur" | "facecam_overlay" | "split";
  aspect: "9:16" | "1:1" | "16:9";
  reframe: "auto" | "center" | "manual";
  zoom: number;
  offset_x: number;
  offset_y: number;
  lock: boolean;
  facecam: Rect | null;
  facecam_position: string;
  split_ratio: number;
  facecam_size: number;
  gameplay_fit: "fill" | "fit";
  hide_cam_in_gameplay?: boolean;
  caption_style: Partial<CaptionStyle> | null;
}

export interface Clip {
  id: string;
  project_id: string;
  rank: number;
  start: number;
  end: number;
  duration: number;
  title: string;
  reason: string;
  score: number;
  scores: Record<string, number | string>;
  tags: string[];
  transcript: string;
  social: Social;
  edit: Partial<Edit>;
  status: "suggested" | "selected" | "rejected";
  origin: "auto" | "manual";
  has_thumb: boolean;
  has_preview: boolean;
  preview_mtime: number | null;
  preview_stale: boolean;
  preview_aspect?: string;
  custom_words: boolean;
  exports: ExportRow[];
  created_at: number;
  updated_at: number;
  project_name?: string;
}

export interface Word { s: number; e: number; w: string; p?: number }
export interface Segment { start: number; end: number; text: string }

export interface ClipDetail extends Clip {
  words: Word[];
  segments: Segment[];
  edit_merged: Edit;
  caption_style_merged: CaptionStyle;
  project: {
    id: string; name: string; duration: number; width: number; height: number; fps: number;
    settings: ProjectSettings; source_type: string; facecam: Rect | null; has_proxy: boolean;
  };
  siblings: { id: string; title: string; score: number }[];
}

export interface CaptionPage {
  start: number;
  end: number;
  lines: Word[][];
}

export interface Options {
  caption_presets: { id: string; label: string; style: CaptionStyle }[];
  fonts: string[];
  animations: string[];
  styles: string[];
  dimensions: Record<string, string>;
  moment_types: string[];
  languages: string[];
  default_project_settings: ProjectSettings;
  default_edit: Edit;
  whisper_models: string[];
  platforms: Record<string, Platform>;
  safe_areas: Record<string, SafeArea>;
}

export interface Stats {
  projects: number;
  videos_processed: number;
  hours_processed: number;
  clips_generated: number;
  clips_selected: number;
  exports: number;
  storage: { projects: number; exports: number; models: number; disk_free: number; disk_total: number; data_dir: string };
  recent_projects: Project[];
  active_jobs: Job[];
}

export interface SystemInfo {
  os: { system: string; release: string; version: string; machine: string; python: string };
  cpu: { name: string; physical_cores: number; logical_cores: number };
  ram: { total_gb: number; available_gb: number };
  gpus: { vendor: string; name: string; driver: string; memory_mb: number | null; compute_capability: string }[];
  gpu_names: string[];
  cuda: { available: boolean; devices: number; compute_types: string[]; ctranslate2?: string; error?: string };
  ffmpeg: { path: string | null; version: string | null };
  ffprobe: { path: string | null; version: string | null };
  encoders: Record<string, boolean>;
  disk: { path: string; free_gb: number; total_gb: number };
  recommended: { whisper_device: string; whisper_compute_type: string; whisper_model: string; video_encoder: string };
  runtime: { whisper_device: string | null; whisper_compute_type: string | null; whisper_model?: string; whisper_error: string | null };
}

export interface AppSettings {
  transcription: { model: string; device: string; compute_type: string; beam_size: number; vad_filter: boolean };
  ai: {
    provider: "none" | "ollama" | "openai" | "anthropic";
    ollama_url: string; ollama_model: string;
    openai_base_url: string; openai_model: string; openai_api_key: string; openai_api_key_set: boolean;
    anthropic_model: string; anthropic_api_key: string; anthropic_api_key_set: boolean;
    max_candidates: number;
  };
  export: { encoder: string; quality: string; resolution: string; aspect: string; normalize_audio: boolean };
  privacy: { allow_model_downloads: boolean };
}

export const ACTIVE_STATUSES: JobStatus[] = [
  "queued", "importing", "extracting_audio", "transcribing", "analyzing", "finding_moments", "generating_clips", "rendering",
];
export const isActive = (s: JobStatus) => ACTIVE_STATUSES.includes(s);

// ------------------------------------------------------------------ autopilot
export interface AutopilotClip {
  file: string;
  title: string;
  duration: number | null;
  at: string | null;
  at_seconds: number | null;
  hook: string | null;
  hashtags: string[];
  category: string | null;
  description: string | null;
  thumb: string | null;
  size: number;
}

export interface AutopilotRun {
  id: string;
  source: string;
  status: "running" | "completed" | "failed" | "stopped";
  live: boolean;
  stream_ended: boolean;
  title: string;
  phase: string;
  folder: string | null;
  clip_count: number;
  started_at: number;
  ended_at: number | null;
  error: string | null;
  summary: { total_seconds?: number; clips?: number } | null;
  clips?: AutopilotClip[];
  log_tail?: string[];
}

export const autopilotFile = (runId: string, path: string, bust?: number | string | null) =>
  mediaUrl(`/autopilot/${runId}/file?path=${encodeURIComponent(path)}`, bust);
