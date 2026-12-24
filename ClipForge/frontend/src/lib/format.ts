export function fmtTime(t: number | null | undefined, withMs = false): string {
  if (t == null || !isFinite(t)) return "--:--";
  const neg = t < 0;
  t = Math.abs(t);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = Math.floor(t % 60);
  const ms = Math.floor((t - Math.floor(t)) * 10);
  const base = h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
  return (neg ? "-" : "") + base + (withMs ? `.${ms}` : "");
}

/** Parse "1:02:03.5", "2:03.4", "93.5" → seconds */
export function parseTime(str: string): number | null {
  const s = str.trim();
  if (!s) return null;
  const parts = s.split(":").map((p) => p.trim());
  if (parts.some((p) => p === "" || isNaN(Number(p)))) return null;
  let total = 0;
  for (const p of parts) total = total * 60 + Number(p);
  return total;
}

export function fmtDuration(sec: number | null | undefined): string {
  if (sec == null || !isFinite(sec)) return "—";
  sec = Math.round(sec);
  if (sec < 60) return `${sec}s`;
  const h = Math.floor(sec / 3600);
  if (h) return `${h}h ${Math.round((sec % 3600) / 60)}m`;
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return s ? `${m}m ${s}s` : `${m}m`;
}

export function fmtBytes(b: number | null | undefined): string {
  if (b == null || !isFinite(b)) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (b >= 1024 && i < u.length - 1) {
    b /= 1024;
    i++;
  }
  return `${b.toFixed(b >= 100 || i === 0 ? 0 : 1)} ${u[i]}`;
}

export function fmtAgo(ts: number | null | undefined): string {
  if (!ts) return "—";
  const d = Date.now() / 1000 - ts;
  if (d < 45) return "just now";
  if (d < 3600) return `${Math.round(d / 60)} min ago`;
  if (d < 86400) return `${Math.round(d / 3600)} h ago`;
  if (d < 86400 * 7) return `${Math.round(d / 86400)} d ago`;
  return new Date(ts * 1000).toLocaleDateString();
}

export const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  importing: "Importing",
  extracting_audio: "Extracting audio",
  transcribing: "Transcribing",
  analyzing: "Analyzing",
  finding_moments: "Finding moments",
  generating_clips: "Generating clips",
  rendering: "Rendering",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
  processing: "Processing",
  ready: "Ready",
  draft: "Draft",
};

export const PIPELINE_STAGES = [
  "importing",
  "extracting_audio",
  "transcribing",
  "analyzing",
  "finding_moments",
  "generating_clips",
] as const;

export function clamp(v: number, a: number, b: number) {
  return Math.max(a, Math.min(b, v));
}
