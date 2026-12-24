"use client";
import clsx from "clsx";
import type { AppSettings } from "@/lib/api";
import { Label, Segmented, Toggle } from "./ui";

export type PlatformId = "reels" | "shorts" | "tiktok" | "square" | "landscape" | "custom";

export const EXPORT_PRESETS: { id: Exclude<PlatformId, "custom">; label: string; aspect: "9:16" | "1:1" | "16:9"; size: string }[] = [
  { id: "reels", label: "Instagram Reels", aspect: "9:16", size: "1080 × 1920" },
  { id: "shorts", label: "YouTube Shorts", aspect: "9:16", size: "1080 × 1920" },
  { id: "tiktok", label: "TikTok", aspect: "9:16", size: "1080 × 1920" },
  { id: "square", label: "Square Social", aspect: "1:1", size: "1080 × 1080" },
  { id: "landscape", label: "YouTube Landscape", aspect: "16:9", size: "1920 × 1080" },
];

export function presetForAspect(aspect?: string): PlatformId {
  return aspect === "1:1" ? "square" : aspect === "16:9" ? "landscape" : "shorts";
}

export interface ExportOpts {
  platform: PlatformId;
  resolution: "1080" | "720" | "480";
  aspect: "" | "9:16" | "1:1" | "16:9";
  burn_subtitles: boolean;
  normalize_audio: boolean;
  quality: "high" | "balanced" | "small";
  bitrate: string;
  encoder: "auto" | "nvenc" | "x264";
  watermark: { text: string; position: string; opacity: number };
  filename: string;
}

export function defaultExportOpts(s?: AppSettings | null, platform: PlatformId = "shorts"): ExportOpts {
  const p = EXPORT_PRESETS.find((x) => x.id === platform);
  return {
    platform,
    resolution: p ? "1080" : ((s?.export.resolution as ExportOpts["resolution"]) ?? "1080"),
    aspect: p ? p.aspect : "",
    burn_subtitles: true,
    normalize_audio: s?.export.normalize_audio ?? true,
    quality: (s?.export.quality as ExportOpts["quality"]) ?? "balanced",
    bitrate: "",
    encoder: (s?.export.encoder as ExportOpts["encoder"]) ?? "auto",
    watermark: { text: "", position: "top-right", opacity: 0.6 },
    filename: "",
  };
}

export function toApiOpts(o: ExportOpts, overwrite = false) {
  return {
    platform: o.platform === "custom" ? null : o.platform,
    resolution: o.resolution,
    aspect: o.aspect || null,
    burn_subtitles: o.burn_subtitles,
    normalize_audio: o.normalize_audio,
    quality: o.quality,
    bitrate: o.bitrate ? Number(o.bitrate) : null,
    encoder: o.encoder,
    watermark: o.watermark.text.trim() ? { ...o.watermark, size: 34 } : null,
    filename: o.filename.trim() || null,
    overwrite,
  };
}

export function ExportOptionsForm({ value, onChange, single, nvenc }: { value: ExportOpts; onChange: (v: ExportOpts) => void; single?: boolean; nvenc?: boolean }) {
  const set = (p: Partial<ExportOpts>) => onChange({ ...value, ...p });
  const res = Number(value.resolution);
  const a = value.aspect || "9:16";
  const dims = a === "9:16" ? `${res} × ${Math.round(res * 16 / 9 / 2) * 2}` : a === "1:1" ? `${res} × ${res}` : `${Math.round(res * 16 / 9 / 2) * 2} × ${res}`;
  return (
    <div className="space-y-4">
      <div>
        <Label>Export preset</Label>
        <div className="grid grid-cols-3 gap-1.5">
          {EXPORT_PRESETS.map((p) => (
            <button key={p.id} type="button" onClick={() => set({ platform: p.id, aspect: p.aspect, resolution: "1080" })}
              className={clsx("rounded-lg border px-2 py-1.5 text-left transition-colors cursor-pointer",
                value.platform === p.id ? "border-ember-500/60 bg-ember-500/8" : "border-ink-800 hover:border-ink-700")}>
              <div className="text-[12px] font-medium leading-tight">{p.label}</div>
              <div className="num mt-0.5 text-[10.5px] text-ink-500">{p.size}</div>
            </button>
          ))}
          <button type="button" onClick={() => set({ platform: "custom" })}
            className={clsx("rounded-lg border px-2 py-1.5 text-left transition-colors cursor-pointer",
              value.platform === "custom" ? "border-ember-500/60 bg-ember-500/8" : "border-ink-800 hover:border-ink-700")}>
            <div className="text-[12px] font-medium leading-tight">Custom</div>
            <div className="mt-0.5 text-[10.5px] text-ink-500">size & ratio</div>
          </button>
        </div>
        <p className="num mt-2 text-[11.5px] text-ink-400">
          {value.aspect ? dims : "each clip's own format"} · MP4 · H.264 · AAC · source frame rate (CFR, max 60)
        </p>
      </div>
      {value.platform === "custom" && (
        <div className="grid grid-cols-2 gap-4">
          <div>
            <Label>Resolution</Label>
            <Segmented size="sm" value={value.resolution} onChange={(v) => set({ resolution: v })}
              options={[{ value: "1080", label: "1080p" }, { value: "720", label: "720p" }, { value: "480", label: "480p" }]} />
          </div>
          <div>
            <Label>Aspect ratio</Label>
            <Segmented size="sm" value={value.aspect} onChange={(v) => set({ aspect: v })}
              options={[{ value: "", label: "Clip" }, { value: "9:16", label: "9:16" }, { value: "1:1", label: "1:1" }, { value: "16:9", label: "16:9" }]} />
          </div>
        </div>
      )}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <Label>Quality</Label>
          <Segmented size="sm" value={value.quality} onChange={(v) => set({ quality: v })}
            options={[{ value: "high", label: "High" }, { value: "balanced", label: "Balanced" }, { value: "small", label: "Small file" }]} />
        </div>
        <div>
          <Label hint="optional">Bitrate (Mbps)</Label>
          <input className="field num py-1.5" type="number" min={1} max={80} step={0.5} placeholder="Auto (quality-based)"
            value={value.bitrate} onChange={(e) => set({ bitrate: e.target.value })} />
        </div>
      </div>
      <div>
        <Label>Encoder</Label>
        <Segmented size="sm" value={value.encoder} onChange={(v) => set({ encoder: v })}
          options={[
            { value: "auto", label: nvenc ? "Auto (GPU)" : "Auto" },
            { value: "nvenc", label: "NVIDIA NVENC", title: nvenc ? "Hardware encoder" : "Not available on this PC — falls back to CPU" },
            { value: "x264", label: "CPU x264" },
          ]} />
      </div>
      <div className="space-y-3 rounded-lg border border-ink-800 p-3">
        <Toggle checked={value.burn_subtitles} onChange={(v) => set({ burn_subtitles: v })} label="Burn in captions" hint="Off = clean video without subtitles" />
        <Toggle checked={value.normalize_audio} onChange={(v) => set({ normalize_audio: v })} label="Normalize audio" hint="EBU R128 loudness to −14 LUFS (social media standard)" />
      </div>
      <div>
        <Label hint="optional">Watermark text</Label>
        <div className="flex gap-2">
          <input className="field py-1.5" placeholder="@yourchannel" value={value.watermark.text}
            onChange={(e) => set({ watermark: { ...value.watermark, text: e.target.value } })} />
          <select className="field w-40 py-1.5" value={value.watermark.position}
            onChange={(e) => set({ watermark: { ...value.watermark, position: e.target.value } })}>
            <option value="top-right">Top right</option>
            <option value="top-left">Top left</option>
            <option value="bottom-right">Bottom right</option>
            <option value="bottom-left">Bottom left</option>
          </select>
        </div>
      </div>
      {single && (
        <div>
          <Label hint="defaults to the clip title">File name</Label>
          <input className="field py-1.5" placeholder="my-clip" value={value.filename} onChange={(e) => set({ filename: e.target.value })} />
        </div>
      )}
    </div>
  );
}
