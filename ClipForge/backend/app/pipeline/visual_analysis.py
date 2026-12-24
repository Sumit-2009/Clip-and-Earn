"""Visual analysis: scene cuts, motion intensity, face presence and facecam detection.

Frames are piped from FFmpeg at low resolution / low frame rate, so even an
8 hour 1080p recording is analysed with a few MB of RAM.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import cv2
import numpy as np

from ..jobs import JobContext
from . import faces
from .media import NO_WINDOW, ffmpeg


def frame_size(src_w: int, src_h: int, width: int) -> tuple[int, int]:
    h = int(round(width * src_h / max(1, src_w) / 2) * 2)
    return width, max(2, h)


def read_frames(src: str | Path, src_w: int, src_h: int, width: int, fps: float, start: float = 0.0,
                duration: float | None = None, gray: bool = False, ctx: JobContext | None = None,
                keyframes_only: bool = False) -> Iterator[tuple[float, np.ndarray]]:
    w, h = frame_size(src_w, src_h, width)
    ch = 1 if gray else 3
    args = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin"]
    if keyframes_only:
        args += ["-skip_frame", "nokey"]
    if start > 0:
        args += ["-ss", f"{start:.3f}"]
    args += ["-i", str(src)]
    if duration is not None:
        args += ["-t", f"{duration:.3f}"]
    args += ["-an", "-sn", "-vf", f"fps={fps},scale={w}:{h}:flags=area",
             "-pix_fmt", "gray" if gray else "bgr24", "-f", "rawvideo", "pipe:1"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
                            bufsize=w * h * ch * 4)
    if ctx:
        ctx.register(proc)
    size = w * h * ch
    i = 0
    try:
        assert proc.stdout
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            arr = np.frombuffer(buf, dtype=np.uint8).reshape((h, w) if gray else (h, w, 3))
            yield start + i / fps, arr
            i += 1
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        if ctx:
            ctx.unregister(proc)


def scene_motion(src: Path, info: dict, ctx: JobContext, on_progress: Callable[[float], None]) -> dict:
    """Frame-difference based scene cut + motion intensity at 2 Hz."""
    duration = info["duration"] or 1
    fps = float(info.get("analysis_fps") or 2.0)
    # very long streams (and chunks of a livestream): keyframe-only decode is 10-100x faster
    keyframes_only = bool(info.get("keyframes_only")) or duration > 3 * 3600
    diffs: list[float] = []
    bright: list[float] = []
    prev = None
    for t, fr in read_frames(src, info["width"], info["height"], 96, fps, gray=True, ctx=ctx,
                             keyframes_only=keyframes_only):
        f = fr.astype(np.int16)
        diffs.append(0.0 if prev is None else float(np.mean(np.abs(f - prev))))
        bright.append(float(f.mean()))
        prev = f
        if len(diffs) % 50 == 0:
            ctx.check()
            on_progress(min(1.0, t / duration))
    d = np.array(diffs, dtype=np.float32)
    if keyframes_only and len(d):
        # Duplicated frames (between keyframes) have exactly zero difference.
        nz = d.copy()
        nz[nz == 0] = np.nan
        motion = np.nan_to_num(nz, nan=np.nanmedian(nz) if np.isfinite(np.nanmedian(nz)) else 0)
    else:
        motion = d
    cuts = []
    if len(d) > 4:
        local = np.convolve(motion, np.ones(9) / 9, mode="same")
        for i in range(1, len(d)):
            if d[i] > max(22.0, 3.0 * local[i]) and (not cuts or i / fps - cuts[-1] > 1.0):
                cuts.append(round(i / fps, 2))
    return {"fps": fps, "motion": motion.astype(np.float32), "brightness": np.array(bright, np.float32),
            "cuts": np.array(cuts, np.float32), "keyframes_only": keyframes_only}


def save(path: Path, v: dict) -> None:
    np.savez_compressed(path, motion=v["motion"], brightness=v["brightness"], cuts=v["cuts"],
                        fps=np.array([v["fps"]]))


def load(path: Path) -> dict:
    z = np.load(path)
    return {"motion": z["motion"], "brightness": z["brightness"], "cuts": z["cuts"], "fps": float(z["fps"][0])}


def _grab(src: Path, t: float, width: int, info: dict) -> np.ndarray | None:
    w, h = frame_size(info["width"], info["height"], width)
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(src),
                        "-frames:v", "1", "-vf", f"scale={w}:{h}", "-pix_fmt", "bgr24", "-f", "rawvideo",
                        "pipe:1"], capture_output=True, creationflags=NO_WINDOW, timeout=60)
    if len(r.stdout) < w * h * 3:
        return None
    return np.frombuffer(r.stdout[: w * h * 3], np.uint8).reshape(h, w, 3)


def face_survey(src: Path, info: dict, ctx: JobContext, samples: int = 40,
                on_progress: Callable[[float], None] | None = None) -> dict:
    """Sample frames across the video to learn where faces are and whether a facecam exists."""
    dur = info["duration"] or 0
    if dur <= 0 or not info.get("has_video"):
        return {"samples": 0, "face_ratio": 0, "facecam": None, "main_face": None}
    times = np.linspace(dur * 0.03, dur * 0.97, samples)
    width = 640
    boxes: list[list[dict]] = []
    edge_acc = None
    timeline = []
    previous = None
    for i, t in enumerate(times):
        ctx.check()
        fr = _grab(src, float(t), width, info)
        if fr is None:
            continue
        boxes.append(faces.detect(fr))
        visible = boxes[-1]
        primary = max(visible, key=lambda f: f["w"] * f["h"], default=None)
        movement = 0
        if primary:
            center = (primary["x"] + primary["w"]/2, primary["y"] + primary["h"]/2)
            if previous:
                movement = float(np.linalg.norm(np.subtract(center, previous)))
            previous = center
        else:
            previous = None
        timeline.append([round(float(t), 2), len(visible), round(movement, 3)])
        e = cv2.Canny(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), 60, 160).astype(np.float32) / 255.0
        edge_acc = e if edge_acc is None else edge_acc + e
        if on_progress:
            on_progress((i + 1) / samples)
    n = len(boxes)
    if n == 0:
        return {"samples": 0, "face_ratio": 0, "facecam": None, "main_face": None}
    persistence = edge_acc / n if edge_acc is not None else None
    with_face = sum(1 for b in boxes if b)
    all_faces = [f for b in boxes for f in b]
    result: dict = {"samples": n, "face_ratio": round(with_face / n, 3), "facecam": None, "main_face": None,
                    "detector": faces.backend_name(), "timeline": timeline}
    if not all_faces:
        return result
    # Cluster face centers on a coarse grid.
    grid: dict[tuple[int, int], list[dict]] = {}
    for f in all_faces:
        cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
        grid.setdefault((int(cx * 8), int(cy * 8)), []).append(f)
    clusters = []
    for key in grid:
        # merge neighbours
        group = [g for k, v in grid.items() if abs(k[0] - key[0]) <= 1 and abs(k[1] - key[1]) <= 1 for g in v]
        frames_hit = len(group) / n
        cx = float(np.median([g["x"] + g["w"] / 2 for g in group]))
        cy = float(np.median([g["y"] + g["h"] / 2 for g in group]))
        fw = float(np.median([g["w"] for g in group]))
        fh = float(np.median([g["h"] for g in group]))
        spread = float(np.std([g["x"] + g["w"] / 2 for g in group]) + np.std([g["y"] + g["h"] / 2 for g in group]))
        clusters.append({"cx": cx, "cy": cy, "w": fw, "h": fh, "hit": frames_hit, "spread": spread})
    clusters.sort(key=lambda c: c["hit"], reverse=True)
    main = clusters[0]
    result["main_face"] = {k: round(v, 4) for k, v in main.items()}
    # Facecam: a small, stable face that is away from the frame center.
    for c in clusters:
        off_center = abs(c["cx"] - 0.5) > 0.18 or abs(c["cy"] - 0.5) > 0.22
        if c["hit"] >= 0.3 and c["w"] < 0.16 and c["spread"] < 0.06 and off_center:
            result["facecam"] = _facecam_rect(c, persistence)
            break
    return result


def _facecam_rect(c: dict, persistence: np.ndarray | None) -> dict:
    """Estimate the facecam overlay rectangle; refine with persistent straight edges."""
    W = H = 1.0
    est = {"x": c["cx"] - c["w"] * 1.9, "y": c["cy"] - c["h"] * 1.6, "w": c["w"] * 3.8, "h": c["h"] * 3.4}
    if persistence is not None:
        ph, pw = persistence.shape
        def col_score(x0: float, y0: float, y1: float) -> float:
            xi = int(np.clip(x0 * pw, 0, pw - 1))
            a, b = int(np.clip(y0 * ph, 0, ph - 1)), int(np.clip(y1 * ph, 1, ph))
            return float(persistence[a:b, max(0, xi - 1):xi + 2].max(axis=1).mean()) if b > a else 0.0

        def row_score(y0: float, x0: float, x1: float) -> float:
            yi = int(np.clip(y0 * ph, 0, ph - 1))
            a, b = int(np.clip(x0 * pw, 0, pw - 1)), int(np.clip(x1 * pw, 1, pw))
            return float(persistence[max(0, yi - 1):yi + 2, a:b].max(axis=0).mean()) if b > a else 0.0

        fx0, fx1 = c["cx"] - c["w"] / 2, c["cx"] + c["w"] / 2
        fy0, fy1 = c["cy"] - c["h"] / 2, c["cy"] + c["h"] / 2
        y_span = (max(0, fy0 - c["h"]), min(1, fy1 + c["h"]))
        x_span = (max(0, fx0 - c["w"]), min(1, fx1 + c["w"]))
        best = {}
        cand_l = np.linspace(max(0, fx0 - 3 * c["w"]), max(0, fx0 - 0.3 * c["w"]), 40)
        cand_r = np.linspace(min(1, fx1 + 0.3 * c["w"]), min(1, fx1 + 3 * c["w"]), 40)
        cand_t = np.linspace(max(0, fy0 - 3 * c["h"]), max(0, fy0 - 0.2 * c["h"]), 40)
        cand_b = np.linspace(min(1, fy1 + 0.2 * c["h"]), min(1, fy1 + 3 * c["h"]), 40)
        for name, cands, fn, span in (("l", cand_l, col_score, y_span), ("r", cand_r, col_score, y_span),
                                      ("t", cand_t, row_score, x_span), ("b", cand_b, row_score, x_span)):
            scores = [fn(v, *span) for v in cands]
            k = int(np.argmax(scores))
            if scores[k] > 0.45:
                best[name] = float(cands[k])
        x0 = best.get("l", est["x"])
        x1 = best.get("r", est["x"] + est["w"])
        y0 = best.get("t", est["y"])
        y1 = best.get("b", est["y"] + est["h"])
        # Frame edges are natural borders for corner facecams.
        if "l" not in best and x0 < 0.04:
            x0 = 0.0
        if "r" not in best and x1 > 0.96:
            x1 = 1.0
        if "t" not in best and y0 < 0.04:
            y0 = 0.0
        if "b" not in best and y1 > 0.96:
            y1 = 1.0
        est = {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "edges_found": len(best)}
    est["x"] = float(np.clip(est["x"], 0, W - 0.05))
    est["y"] = float(np.clip(est["y"], 0, H - 0.05))
    est["w"] = float(np.clip(est["w"], 0.05, W - est["x"]))
    est["h"] = float(np.clip(est["h"], 0.05, H - est["y"]))
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in est.items()}
