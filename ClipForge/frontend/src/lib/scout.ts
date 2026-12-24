import { api, type AutopilotRun, type AutopilotClip } from "./api";

export const defaults = {
  count: 5,
  min_duration: 20,
  max_duration: 60,
  category: "auto",
  aspect: "9:16",
  resolution: "1080",
  preset: "viral_bold",
  intelligence: "auto",
  local_model: "qwen3",
  profile: "balanced",
  caption_script: "original",
  vocabulary: "",
  corrections: true,
  smart_edit: true,
  smart_zoom: true,
  skip_fillers: false,
  noise_reduction: false,
  hook_overlay: false,
  metadata: true,
  animation_strength: 8,
  font_size: 0,
  text_color: "",
  highlight_color: "",
  emphasis: true,
  language: "auto",
  position: "bottom",
  smart_crop: true,
  tracking: true,
  silence: true,
  device: "auto",
  output: "",
  quality: "high",
};
export type Options = typeof defaults;
export type Clip = AutopilotClip & {
  score: number | null;
  reason: string;
  clip_id: string;
  end: number;
  alternative?: string;
  analysis?: {
    label?: string;
    confidence: string;
    signals: Record<string, number>;
    penalties: Record<string, number>;
    evidence: string[];
    review?: object;
  };
};
export type Run = Omit<AutopilotRun, "clips"> & {
  summary: { failed?: number; total_seconds?: number; clips?: number } | null;
  clips: Clip[];
  ai?: { used: boolean; provider: string; model: string; error?: string; cached?: boolean; reviewed: number };
  project_id?: string;
  video_id?: string;
  has_thumb: boolean;
  thumbnail?: string;
  analysis_complete?: boolean;
  total?: number;
  duration?: number;
  channel?: string;
  stage?: string;
  progress?: number;
  eta?: number;
  device?: string;
  config?: Partial<Options>;
  existing?: boolean;
  missing?: number;
};
export type Metadata = {
  video_id: string;
  title: string;
  thumbnail: string;
  uploader: string;
  duration: number;
  max_height: number;
  cached: boolean;
};
export function videoId(text: string) {
  const raw = text.trim();
  if (!raw || raw.length > 2048 || /[\s\\]/.test(raw)) return "";
  try {
    const url = raw.includes("://") ? raw : "https://" + raw;
    const u = new URL(url);
    if (
      !/^https?:\/\/(youtu\.be|(?:(?:www|m|music)\.)?youtube\.com)\//i.test(url) ||
      u.username ||
      u.password
    )
      return "";
    const path = u.pathname.replace(/\/+$/, "");
    const id =
      u.hostname === "youtu.be"
        ? path.slice(1)
        : path === "/watch" && u.searchParams.getAll("v").length === 1
          ? u.searchParams.get("v")
          : path.startsWith("/shorts/")
            ? path.slice(8)
            : "";
    return id && /^[\w-]{11}$/.test(id) ? id : "";
  } catch {
    return "";
  }
}
export function time(seconds?: number | null) {
  if (seconds == null) return "—";
  const s = Math.round(seconds);
  return (
    (s >= 3600 ? Math.floor(s / 3600) + ":" : "") +
    String(Math.floor(s / 60) % 60).padStart(2, "0") +
    ":" +
    String(s % 60).padStart(2, "0")
  );
}
export const start = (source: string, config: Partial<Options>, again = false) =>
  api.post<Run>("/quick", { source, config, again });
export function explain(message: string) {
  const m = message.toLowerCase();
  if (/shorter than|no strong|no clips to export/.test(m))
    return "No complete highlight fits these settings. Try a longer video or lower the minimum duration.";
  if (
    /sign in|not a bot|authentication|age.gate|age verification|private|requires permission|premium|members.only|restricted|drm/.test(
      m,
    )
  )
    return "YouTube requires verification or restricts this video. Use a permitted local copy from Advanced Settings or choose another video.";
  if (/no audio track|no video stream/.test(m))
    return "The source needs both a video and an audio track. Try a different recording.";
  if (/unavailable|removed|does not exist/.test(m))
    return "This video is unavailable. Check the link or choose a different public video.";
  if (/live or upcoming/.test(m))
    return "This stream is still live or scheduled. Try its recording after it finishes.";
  if (/space|disk full/.test(m)) return "Free space on the system and export drives, then retry.";
  if (/timeout|timed out|network|connection|unable to download|resolve/.test(m))
    return "The connection failed. Check your network and retry.";
  if (/permission|access is denied|absolute local|connected drive|winerror/.test(m))
    return "Choose a writable folder on a connected local drive in Advanced Settings.";
  if (/ffmpeg|ffprobe|corrupt|invalid data/.test(m))
    return "The video could not be read or encoded. Check the source. If other videos fail too, run REPAIR-CLIPPER.bat.";
  if (/whisper|cuda|model|memory/.test(m))
    return "Speech recognition could not finish. Close other apps, try CPU mode or run REPAIR-CLIPPER.bat.";
  if (/quality control|render|export/.test(m))
    return "The export failed verification. Check free space and retry using CPU mode.";
  return message.replace(/^.*HTTP \d+: /, "").slice(0, 350);
}
