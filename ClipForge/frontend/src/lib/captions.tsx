"use client";
import type { CSSProperties } from "react";
import type { CaptionPage, CaptionStyle } from "./api";

function hexA(hex: string, a: number) {
  const h = hex.replace("#", "");
  const n = h.length === 3 ? h.split("").map((c) => c + c).join("") : h;
  const r = parseInt(n.slice(0, 2), 16), g = parseInt(n.slice(2, 4), 16), b = parseInt(n.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${a})`;
}

/** CSS that mirrors the ASS style rendered by FFmpeg/libass (scale = frame width / 1080). */
export function lineStyle(s: CaptionStyle, scale: number): CSSProperties {
  const ow = s.outline_width * scale;
  const sh = s.shadow * scale;
  const box = s.background === "box";
  return {
    fontFamily: `"${s.font_family}", "Segoe UI", sans-serif`,
    fontSize: s.font_size * scale,
    fontWeight: s.bold ? 800 : 500,
    color: s.text_color,
    letterSpacing: s.letter_spacing * scale,
    lineHeight: 1.18,
    WebkitTextStroke: !box && ow > 0 ? `${ow * 2}px ${s.outline_color}` : undefined,
    paintOrder: "stroke fill",
    textShadow: sh > 0 ? `${sh}px ${sh}px 0 ${hexA(s.shadow_color, 0.6)}` : undefined,
    background: box ? hexA(s.bg_color, s.bg_opacity) : undefined,
    padding: box ? `${2 * scale}px ${14 * scale}px` : undefined,
    borderRadius: box ? 6 * scale : undefined,
    boxDecorationBreak: "clone",
    WebkitBoxDecorationBreak: "clone",
    whiteSpace: "nowrap",
  };
}

export function CaptionOverlay({
  pages,
  style,
  t,
  width,
  height,
}: {
  pages: CaptionPage[];
  style: CaptionStyle;
  t: number; // seconds relative to clip start
  width: number;
  height?: number;
}) {
  if (!style.enabled) return null;
  const page = pages.find((p) => t >= p.start && t < p.end);
  if (!page) return null;
  const scale = Math.min(width, height ?? Infinity) / 1080; // same rule as the ASS export (short side)
  const flat = page.lines.flat();
  let active = -1;
  flat.forEach((w, i) => {
    if (w.s <= t) active = i;
  });
  const anim = style.animation;
  const fadeIn = anim === "fade" ? Math.min(1, (t - page.start) / 0.12, (page.end - t) / 0.12) : 1;
  let idx = 0;
  return (
    <div
      className="pointer-events-none absolute left-0 right-0 flex flex-col items-center text-center"
      style={{ top: `${style.position_y}%`, transform: "translateY(-50%)", opacity: fadeIn, padding: `0 ${40 * scale}px` }}
    >
      {page.lines.map((line, li) => (
        <div key={li} style={lineStyle(style, scale)}>
          {line.map((w, wi) => {
            const i = idx++;
            let color: string | undefined;
            let transform: string | undefined;
            let opacity = 1;
            if ((anim === "highlight" || anim === "pop") && i === active) color = style.highlight_color;
            if (anim === "pop" && i === active) {
              const k = Math.min(1, (t - w.s) / 0.09);
              transform = `scale(${1.12 - 0.12 * k})`;
            }
            if (anim === "karaoke") color = i <= active ? style.highlight_color : style.unsung_color ?? "#ffffff";
            if (anim === "word" && i > active) opacity = 0;
            return (
              <span key={wi}>
                <span style={{ color, display: "inline-block", transform, opacity, transition: "color 60ms" }}>{w.w}</span>
                {wi < line.length - 1 ? " " : ""}
              </span>
            );
          })}
        </div>
      ))}
    </div>
  );
}

export function PresetTile({ style, label, active, onClick }: { style: CaptionStyle; label: string; active?: boolean; onClick?: () => void }) {
  const scale = 0.16;
  const words = (style.uppercase ? "THIS CHANGED EVERYTHING" : "This changed everything").split(" ");
  return (
    <button
      type="button"
      onClick={onClick}
      className={`group flex flex-col gap-1.5 text-left cursor-pointer`}
    >
      <div
        className={`relative aspect-[9/12] w-full overflow-hidden rounded-lg border transition-colors ${active ? "border-ember-500 ring-2 ring-ember-500/25" : "border-ink-700 group-hover:border-ink-600"}`}
        style={{ background: "linear-gradient(160deg,#2a2f38,#15181d 60%,#0d0f12)" }}
      >
        <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 px-1 text-center">
          <span style={lineStyle({ ...style, font_size: style.font_size * 1.0 }, scale)}>
            {words.map((w, i) => (
              <span key={i} style={{ color: i === 1 && style.animation !== "none" && style.animation !== "fade" ? style.highlight_color : undefined }}>
                {w}{i < words.length - 1 ? " " : ""}
              </span>
            ))}
          </span>
        </div>
      </div>
      <span className={`text-[12px] ${active ? "text-ember-300" : "text-ink-400"}`}>{label}</span>
    </button>
  );
}
