// Mirrors backend/app/pipeline/reframe.py so the preview matches the FFmpeg render.
import type { Edit, Rect } from "./api";

export const ASPECTS: Record<string, number> = { "9:16": 9 / 16, "1:1": 1, "16:9": 16 / 9 };

export interface PxRect { x: number; y: number; w: number; h: number }

export function cropRect(sw: number, sh: number, aspect: number, zoom: number, cx: number, cy: number): PxRect {
  let ch = sh;
  let cw = ch * aspect;
  if (cw > sw) {
    cw = sw;
    ch = cw / aspect;
  }
  const z = Math.max(1, zoom || 1);
  cw /= z;
  ch /= z;
  const x = Math.max(0, Math.min(sw - cw, cx * sw - cw / 2));
  const y = Math.max(0, Math.min(sh - ch, cy * sh - ch / 2));
  return { x, y, w: cw, h: ch };
}

export function regionCrop(sw: number, sh: number, r: Rect, aspect: number): PxRect {
  const rx = r.x * sw, ry = r.y * sh, rw = r.w * sw, rh = r.h * sh;
  const cx = rx + rw / 2, cy = ry + rh / 2;
  let w: number, h: number;
  if (rw / Math.max(1, rh) > aspect) {
    w = rw;
    h = rw / aspect;
  } else {
    h = rh;
    w = rh * aspect;
  }
  if (w > sw) { w = sw; h = sw / aspect; }
  if (h > sh) { h = sh; w = sh * aspect; }
  return { x: Math.max(0, Math.min(sw - w, cx - w / 2)), y: Math.max(0, Math.min(sh - h, cy - h / 2)), w, h };
}

export type TrackPath = [number, number, number][];

export function trackCenter(path: TrackPath | null, rel: number): [number, number] | null {
  if (!path || !path.length) return null;
  const k = Math.max(0, Math.min(path.length - 1, Math.round(rel * 10)));
  return [path[k][1], path[k][2]];
}

/** Draw the clip frame for the given layout onto a canvas (preview of the FFmpeg filter graph). */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  video: HTMLVideoElement,
  edit: Edit,
  W: number,
  H: number,
  center: [number, number] | null,
) {
  const sw = video.videoWidth, sh = video.videoHeight;
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, W, H);
  if (!sw || !sh) return;
  const zoom = edit.zoom || 1;
  const fc = edit.facecam;
  let cx = edit.offset_x, cy = edit.offset_y;
  if (center && edit.layout === "crop" && edit.reframe === "auto" && !edit.lock) {
    cx = center[0];
    cy = zoom > 1.01 ? center[1] + 0.08 : edit.offset_y;
  }
  const draw = (r: PxRect, dx: number, dy: number, dw: number, dh: number, src: CanvasImageSource = video) =>
    ctx.drawImage(src, r.x, r.y, r.w, r.h, dx, dy, dw, dh);

  // Gameplay source for cam layouts: the frame with the original facecam erased (mirrors FFmpeg delogo).
  const camLayout = (edit.layout === "split" || edit.layout === "facecam_overlay") && fc;
  const game: CanvasImageSource = camLayout && edit.hide_cam_in_gameplay !== false ? gameplaySource(video, fc!) : video;

  /** Whole source contained in a panel over a blurred copy (mirrors render.fit_panel). */
  const fitPanel = (px: number, py: number, PW: number, PH: number, valign: "top" | "center" | "bottom", src: CanvasImageSource = video) => {
    ctx.save();
    ctx.beginPath();
    ctx.rect(px, py, PW, PH);
    ctx.clip();
    const s = Math.max(PW / sw, PH / sh);
    ctx.filter = `blur(${Math.max(4, Math.round(PW / 28))}px) brightness(0.85)`;
    ctx.drawImage(src, px + (PW - sw * s) / 2, py + (PH - sh * s) / 2, sw * s, sh * s);
    ctx.filter = "none";
    const z = Math.max(1, zoom);
    const k = Math.min((PW * z) / sw, (PH * z) / sh);
    const fw = sw * k, fh = sh * k;
    const vw = Math.min(fw, PW), vh = Math.min(fh, PH);
    const offX = (fw - vw) * edit.offset_x;
    const dx = px + (PW - vw) / 2;
    const dy = valign === "top" ? py : valign === "bottom" ? py + PH - vh : py + (PH - vh) / 2;
    ctx.drawImage(src, offX / k, ((fh - vh) / 2) / k, vw / k, vh / k, dx, dy, vw, vh);
    ctx.restore();
  };

  const aspectKey = W < H ? "9:16" : W === H ? "1:1" : "16:9";
  const safe = SAFE[aspectKey];
  const fit = edit.gameplay_fit === "fit";
  const layout = aspectKey === "16:9" && edit.layout === "split" ? "facecam_overlay" : edit.layout;

  if (layout === "fit_blur") {
    fitPanel(0, 0, W, H, "center");
    return;
  }
  if (layout === "split" && fc) {
    const fh = Math.round(H * edit.split_ratio);
    const gh = H - fh;
    const cam = regionCrop(sw, sh, fc, W / fh);
    const top = edit.facecam_position !== "bottom";
    draw(cam, 0, top ? 0 : gh, W, fh);
    if (fit) fitPanel(0, top ? fh : 0, W, gh, top ? "top" : "bottom", game);
    else draw(cropRect(sw, sh, W / gh, zoom, cx, cy), 0, top ? fh : 0, W, gh, game);
    return;
  }
  if (layout === "facecam_overlay" && fc) {
    if (fit) fitPanel(0, 0, W, H, "center", game);
    else draw(cropRect(sw, sh, W / H, zoom, cx, cy), 0, 0, W, H, game);
    const cam = regionCrop(sw, sh, fc, (fc.w * sw) / Math.max(1, fc.h * sh));
    const b = Math.max(2, W / 270);
    const cw = Math.min(W, H) * edit.facecam_size * (W <= H ? 1 : 0.9);
    const ch = (cw * cam.h) / cam.w;
    const pos = edit.facecam_position === "top" ? "top-left" : edit.facecam_position === "bottom" ? "bottom-left" : edit.facecam_position;
    const px = pos.includes("left") ? W * safe.left : W - cw - 2 * b - W * safe.right;
    const py = pos.includes("top") ? H * (safe.top + 0.01) : H - ch - 2 * b - H * (safe.bottom + 0.01);
    ctx.fillStyle = "#fff";
    ctx.fillRect(px, py, cw + 2 * b, ch + 2 * b);
    draw(cam, px + b, py + b, cw, ch);
    return;
  }
  draw(cropRect(sw, sh, W / H, zoom, cx, cy), 0, 0, W, H);
}

let _gameCanvas: HTMLCanvasElement | null = null;

/** Copy of the current video frame with the facecam rectangle filled by a heavy blur of its
 *  surroundings — a close visual stand-in for FFmpeg's delogo used in the export. */
function gameplaySource(video: HTMLVideoElement, fc: { x: number; y: number; w: number; h: number }): HTMLCanvasElement {
  const sw = video.videoWidth, sh = video.videoHeight;
  if (!_gameCanvas) _gameCanvas = document.createElement("canvas");
  const c = _gameCanvas;
  if (c.width !== sw || c.height !== sh) { c.width = sw; c.height = sh; }
  const g = c.getContext("2d")!;
  g.filter = "none";
  g.drawImage(video, 0, 0);
  const x = fc.x * sw, y = fc.y * sh, w = fc.w * sw, h = fc.h * sh;
  const m = Math.max(w, h) * 0.35;
  g.save();
  g.beginPath();
  g.rect(x, y, w, h);
  g.clip();
  g.filter = `blur(${Math.round(Math.max(w, h) / 5)}px)`;
  // stretch the border ring over the hole, then blur it — approximates delogo's edge interpolation
  g.drawImage(video, Math.max(0, x - m), Math.max(0, y - m), Math.min(sw, w + 2 * m), Math.min(sh, h + 2 * m), x - m * 0.2, y - m * 0.2, w + m * 0.4, h + m * 0.4);
  g.restore();
  return c;
}

/** Platform UI zones (must match reframe.SAFE_AREAS in the backend). */
export const SAFE: Record<string, { top: number; bottom: number; left: number; right: number }> = {
  "9:16": { top: 0.12, bottom: 0.22, left: 0.06, right: 0.14 },
  "1:1": { top: 0.06, bottom: 0.08, left: 0.05, right: 0.05 },
  "16:9": { top: 0.06, bottom: 0.1, left: 0.05, right: 0.05 },
};

/** Normalized crop window (for the source overview). */
export function cropWindowNorm(edit: Edit, sw: number, sh: number, center: [number, number] | null) {
  const A = ASPECTS[edit.aspect] ?? 9 / 16;
  let cx = edit.offset_x, cy = edit.offset_y;
  if (center && edit.layout === "crop" && edit.reframe === "auto" && !edit.lock) {
    cx = center[0];
    cy = (edit.zoom || 1) > 1.01 ? center[1] + 0.08 : edit.offset_y;
  }
  let aspect = A;
  if (edit.layout === "split" && edit.facecam) aspect = A / (1 - edit.split_ratio);
  const r = cropRect(sw, sh, aspect, edit.zoom || 1, cx, cy);
  return { x: r.x / sw, y: r.y / sh, w: r.w / sw, h: r.h / sh };
}
