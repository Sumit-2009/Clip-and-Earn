"use client";
import { useEffect, useState } from "react";
import { api, type CaptionPage } from "@/lib/api";
import { clamp, fmtTime } from "@/lib/format";

interface Props {
  projectId: string;
  duration: number;
  start: number;
  end: number;
  time: number;
  pages: CaptionPage[];
  onSeek: (t: number) => void;
  onRange: (start: number, end: number, final: boolean) => void;
}

export function Timeline({ projectId, duration, start, end, time, pages, onSeek, onRange }: Props) {
  const [wave, setWave] = useState<number[]>([]);
  const [drag, setDrag] = useState<null | "start" | "end" | "seek">(null);
  // While a handle is dragged the visible window stays put; otherwise it follows the clip range.
  const [frozen, setFrozen] = useState<[number, number] | null>(null);
  const live = windowFor(start, end, duration);
  const w0 = frozen ? frozen[0] : live[0];
  const w1 = frozen ? frozen[1] : live[1];
  const win: [number, number] = [w0, w1];

  useEffect(() => {
    let off = false;
    api.get<{ values: number[] }>(`/projects/${projectId}/waveform?start=${w0}&end=${w1}&points=320`)
      .then((r) => !off && setWave(r.values))
      .catch(() => {});
    return () => { off = true; };
  }, [projectId, w0, w1]);

  const span = w1 - w0;
  const pct = (t: number) => ((t - w0) / span) * 100;
  /** Time under the pointer, measured against the track element (not a ref read during render). */
  const tAt = (e: React.PointerEvent) => {
    const track = (e.currentTarget as HTMLElement).closest("[data-track]") as HTMLElement;
    const r = track.getBoundingClientRect();
    return clamp(w0 + ((e.clientX - r.left) / r.width) * span, 0, duration);
  };

  const onDown = (kind: "start" | "end" | "seek") => (e: React.PointerEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDrag(kind);
    setFrozen([w0, w1]);
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    if (kind === "seek") onSeek(tAt(e));
  };
  const onMove = (e: React.PointerEvent) => {
    if (!drag) return;
    const t = tAt(e);
    if (drag === "seek") onSeek(t);
    else if (drag === "start") onRange(Math.min(t, end - 1), end, false);
    else onRange(start, Math.max(t, start + 1), false);
  };
  const onUp = (e: React.PointerEvent) => {
    if (!drag) return;
    const kind = drag;
    setDrag(null);
    setFrozen(null);
    if (kind !== "seek") {
      const t = tAt(e);
      if (kind === "start") onRange(Math.min(t, end - 1), end, true);
      else onRange(start, Math.max(t, start + 1), true);
    }
  };

  // ticks
  const step = span > 600 ? 60 : span > 240 ? 30 : span > 90 ? 10 : 5;
  const ticks: number[] = [];
  for (let t = Math.ceil(win[0] / step) * step; t <= win[1]; t += step) ticks.push(t);

  return (
    <div className="select-none">
      <div
        data-track
        className="relative h-[92px] cursor-text overflow-hidden rounded-lg border border-ink-800 bg-ink-925"
        onPointerDown={onDown("seek")}
        onPointerMove={onMove}
        onPointerUp={onUp}
      >
        {/* waveform */}
        <svg className="absolute inset-x-0 top-2 bottom-6 h-[calc(100%-2rem)] w-full" viewBox={`0 0 ${Math.max(1, wave.length)} 100`} preserveAspectRatio="none">
          {wave.map((v, i) => {
            const t = win[0] + ((i + 0.5) / wave.length) * span;
            const inside = t >= start && t <= end;
            const h = Math.max(3, v * 100);
            return (
              <rect key={i} x={i + 0.15} width={0.7} y={(100 - h) / 2} height={h}
                fill={inside ? "var(--color-ember-500)" : "var(--color-ink-600)"} opacity={inside ? 0.8 : 0.55} />
            );
          })}
        </svg>
        {/* caption page markers */}
        <div className="absolute inset-x-0 bottom-1.5 h-2.5">
          {pages.map((p, i) => (
            <div key={i} className="absolute h-full rounded-[2px] bg-ink-600/70" style={{
              left: `${pct(start + p.start)}%`, width: `${Math.max(0.2, ((p.end - p.start) / span) * 100)}%`,
            }} />
          ))}
        </div>
        {/* outside range shading */}
        <div className="pointer-events-none absolute inset-y-0 left-0 bg-ink-950/55" style={{ width: `${clamp(pct(start), 0, 100)}%` }} />
        <div className="pointer-events-none absolute inset-y-0 right-0 bg-ink-950/55" style={{ width: `${clamp(100 - pct(end), 0, 100)}%` }} />
        {/* range frame */}
        <div className="pointer-events-none absolute inset-y-0 border-y-2 border-ember-500/80" style={{ left: `${pct(start)}%`, width: `${pct(end) - pct(start)}%` }} />
        {(["start", "end"] as const).map((k) => (
          <div
            key={k}
            onPointerDown={onDown(k)}
            className="absolute inset-y-0 z-10 flex w-3.5 cursor-ew-resize items-center justify-center bg-ember-500 hover:bg-ember-400"
            style={{ left: `calc(${pct(k === "start" ? start : end)}% - ${k === "start" ? 0 : 14}px)`, borderRadius: k === "start" ? "6px 0 0 6px" : "0 6px 6px 0" }}
            title={k === "start" ? "Drag to change the start" : "Drag to change the end"}
          >
            <div className="h-6 w-0.5 rounded bg-white/80" />
          </div>
        ))}
        {/* playhead */}
        {time >= win[0] && time <= win[1] && (
          <div className="pointer-events-none absolute inset-y-0 z-20 w-px bg-white" style={{ left: `${pct(time)}%` }}>
            <div className="absolute -left-[5px] -top-px h-0 w-0 border-x-[5px] border-t-[7px] border-x-transparent border-t-white" />
          </div>
        )}
      </div>
      <div className="relative mt-1 h-4 text-[10.5px] text-ink-500">
        {ticks.map((t) => (
          <span key={t} className="num absolute -translate-x-1/2" style={{ left: `${pct(t)}%` }}>{fmtTime(t)}</span>
        ))}
      </div>
    </div>
  );
}

function windowFor(start: number, end: number, duration: number): [number, number] {
  const len = end - start;
  const pad = Math.max(8, len * 0.4);
  return [Math.max(0, start - pad), Math.min(duration || end + pad, end + pad)];
}
