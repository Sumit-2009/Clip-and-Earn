"""Intelligent reframing: crop geometry, face tracking and active-speaker selection.

Active speaker detection is a visual heuristic (no diarization model): for every
detected face we measure motion in the mouth region between samples; the face
that keeps "talking" wins, with hysteresis so the crop does not ping-pong.
If no face is found the crop holds its position (or uses center / manual).
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..jobs import JobContext
from . import faces
from .visual_analysis import read_frames

ASPECTS = {"9:16": 9 / 16, "1:1": 1.0, "16:9": 16 / 9}

# Fractions of the frame covered by platform UI (conservative union of Instagram Reels,
# YouTube Shorts and TikTok overlays: header, caption/username block, action buttons).
# Captions and facecam overlays are kept out of these zones.
SAFE_AREAS = {
    "9:16": {"top": 0.12, "bottom": 0.22, "left": 0.06, "right": 0.14},
    "1:1": {"top": 0.06, "bottom": 0.08, "left": 0.05, "right": 0.05},
    "16:9": {"top": 0.06, "bottom": 0.10, "left": 0.05, "right": 0.05},
}

STANDARD_FPS = [23.976, 24.0, 25.0, 29.97, 30.0, 48.0, 50.0, 59.94, 60.0]


def output_fps(src_fps: float | None) -> float:
    """Preserve the source frame rate when it is a normal one; snap near-misses (VFR phone
    footage, 29.83…) to the closest standard rate, cap high-refresh captures at 60 fps."""
    if not src_fps or src_fps < 10 or src_fps > 1000:
        return 30.0
    if src_fps > 61:
        return 60.0
    best = min(STANDARD_FPS, key=lambda f: abs(f - src_fps))
    return best if abs(best - src_fps) / best < 0.04 else 30.0
TRACK_FPS = 5.0
PATH_HZ = 10.0

DEFAULT_EDIT: dict[str, Any] = {
    "layout": "crop",            # crop | fit_blur | facecam_overlay | split
    "aspect": "9:16",
    "reframe": "auto",           # auto | center | manual
    "zoom": 1.0,
    "offset_x": 0.5,
    "offset_y": 0.5,
    "lock": False,
    "facecam": None,             # {x,y,w,h} normalized
    "facecam_position": "top",   # split: top|bottom ; overlay: top-left|top-right|bottom-left|bottom-right
    "split_ratio": 0.4,
    "facecam_size": 0.42,
    "gameplay_fit": "fill",      # split/overlay: fill = crop gameplay to the panel, fit = whole gameplay + blur fill
    "hide_cam_in_gameplay": True,  # split/overlay: erase the original facecam from the gameplay picture
    "caption_style": None,       # overrides project caption style when set
}


def output_size(aspect: str, resolution: str | int) -> tuple[int, int]:
    r = int(resolution)
    a = ASPECTS.get(aspect, 9 / 16)
    if a < 1:
        w, h = r, int(round(r / a))
    elif a > 1:
        w, h = int(round(r * a)), r
    else:
        w = h = r
    return w - w % 2, h - h % 2


def crop_rect(src_w: int, src_h: int, aspect: float, zoom: float, cx: float, cy: float) -> tuple[int, int, int, int]:
    """Crop window (pixels) of the given aspect, zoomed, centered at (cx, cy) normalized."""
    ch = float(src_h)
    cw = ch * aspect
    if cw > src_w:
        cw = float(src_w)
        ch = cw / aspect
    z = max(1.0, float(zoom))
    cw, ch = cw / z, ch / z
    cw_i = max(2, int(cw) - int(cw) % 2)
    ch_i = max(2, int(ch) - int(ch) % 2)
    x = int(round(cx * src_w - cw_i / 2))
    y = int(round(cy * src_h - ch_i / 2))
    x = max(0, min(src_w - cw_i, x))
    y = max(0, min(src_h - ch_i, y))
    return cw_i, ch_i, x, y


def region_crop(src_w: int, src_h: int, rect: dict, aspect: float) -> tuple[int, int, int, int]:
    """Expand a normalized rect to the target aspect around its center (for facecam panels)."""
    rx, ry, rw, rh = rect["x"] * src_w, rect["y"] * src_h, rect["w"] * src_w, rect["h"] * src_h
    cx, cy = rx + rw / 2, ry + rh / 2
    if rw / max(1, rh) > aspect:
        h = rw / aspect
        w = rw
    else:
        w = rh * aspect
        h = rh
    if w > src_w:
        w, h = src_w, src_w / aspect
    if h > src_h:
        h, w = src_h, src_h * aspect
    w_i, h_i = int(w) - int(w) % 2, int(h) - int(h) % 2
    x = int(max(0, min(src_w - w_i, cx - w_i / 2)))
    y = int(max(0, min(src_h - h_i, cy - h_i / 2)))
    return max(2, w_i), max(2, h_i), x, y


def _inside(face: dict, rect: dict | None) -> bool:
    if not rect:
        return False
    cx, cy = face["x"] + face["w"] / 2, face["y"] + face["h"] / 2
    return rect["x"] <= cx <= rect["x"] + rect["w"] and rect["y"] <= cy <= rect["y"] + rect["h"]


def track_key(start: float, end: float, edit: dict) -> str:
    raw = json.dumps([round(start, 2), round(end, 2), edit.get("aspect"), edit.get("layout"),
                      edit.get("facecam") if edit.get("layout") == "crop" else None, 6])
    return hashlib.md5(raw.encode()).hexdigest()[:10]


def compute_track(src: Path, info: dict, start: float, end: float, aspect: float, exclude: dict | None,
                  ctx: JobContext | None = None, on_progress=None) -> dict:
    W, H = info["width"], info["height"]
    width = 640 if W >= 640 else W
    dur = max(0.1, end - start)
    samples: list[dict] = []
    tracks: list[dict] = []  # {id, cx, cy, w, act, last_t}
    prev_gray = None
    next_id = 0
    for t, fr in read_frames(src, W, H, width, info.get("track_fps",TRACK_FPS), start=start, duration=dur, ctx=ctx):
        gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (64, 36), interpolation=cv2.INTER_AREA).astype(np.int16)
        cut = prev_gray is not None and float(np.mean(np.abs(small - prev_gray[0]))) > 28
        dets = [f for f in faces.detect(fr) if f["score"] > 0.6 and not _inside(f, exclude)]
        if cut:
            tracks = []
        seen = []
        gh, gw = gray.shape
        for f in dets:
            cx, cy = f["x"] + f["w"] / 2, f["y"] + f["h"] / 2
            # mouth-region activity vs previous sample
            mx0 = int(max(0, (f["mx"] - f["w"] * 0.3) * gw)); mx1 = int(min(gw, (f["mx"] + f["w"] * 0.3) * gw))
            my0 = int(max(0, (f["my"] - f["h"] * 0.15) * gh)); my1 = int(min(gh, (f["my"] + f["h"] * 0.2) * gh))
            act = 0.0
            if not cut and prev_gray is not None and mx1 > mx0 + 2 and my1 > my0 + 2:
                a = gray[my0:my1, mx0:mx1].astype(np.int16)
                b = prev_gray[1][my0:my1, mx0:mx1].astype(np.int16)
                if a.shape == b.shape:
                    act = float(np.mean(np.abs(a - b)))
            best, bd = None, 1e9
            for tr in tracks:
                d = math.hypot(tr["cx"] - cx, tr["cy"] - cy)
                if d < bd and d < 0.12 and tr not in seen:
                    best, bd = tr, d
            if best is None:
                best = {"id": next_id, "cx": cx, "cy": cy, "w": f["w"], "h": f["h"], "act": act}
                next_id += 1
                tracks.append(best)
            best.update(cx=cx, cy=cy, w=f["w"], h=f["h"], last_t=t)
            best["act"] = 0.7 * best["act"] + 0.3 * act
            seen.append(best)
        tracks = [tr for tr in tracks if t - tr.get("last_t", t) < 1.0]
        samples.append({"t": t - start, "cut": bool(cut), "faces": [dict(tr) for tr in seen]})
        prev_gray = (small, gray)
        if on_progress:
            on_progress(min(1.0, (t - start) / dur))
        if ctx:
            ctx.check()
    return _plan(samples, W, H, aspect, dur)


def _plan(samples: list[dict], W: int, H: int, aspect: float, dur: float) -> dict:
    crop_w_norm = min(1.0, (H * aspect) / W)
    targets: list[tuple[float, float | None, float | None, bool]] = []
    current_id = None
    challenger, challenger_since = None, 0.0
    with_face = 0
    multi=unsafe=uncertain=0
    lowest=0.
    for s in samples:
        fs = s["faces"]
        if s["cut"]:
            current_id = challenger = None
        if not fs:
            targets.append((s["t"], None, None, s["cut"]))
            continue
        with_face += 1
        multi+=len(fs)>1
        lowest=max(lowest,max(f["cy"]+f.get("h",0)/2 for f in fs))
        if len(fs)>1 and sorted(f["act"] for f in fs)[-2]*1.35+2>=max(f["act"] for f in fs):
            uncertain+=1
        xs = [f["cx"] for f in fs]
        span = (max(f["cx"] + f["w"] / 2 for f in fs) - min(f["cx"] - f["w"] / 2 for f in fs))
        if len(fs) > 1 and span < crop_w_norm * 0.85:
            # everyone fits: frame the group
            cx = (min(xs) + max(xs)) / 2
            cy = float(np.mean([f["cy"] for f in fs]))
            targets.append((s["t"], cx, cy, s["cut"]))
            continue
        by_id = {f["id"]: f for f in fs}
        if current_id not in by_id:
            current_id = max(fs, key=lambda f: (f["act"] + 0.5, f["w"]))["id"]
        loudest = max(fs, key=lambda f: f["act"])
        cur = by_id[current_id]
        if loudest["id"] != current_id and loudest["act"] > cur["act"] * 1.5 + 0.5:
            if challenger != loudest["id"]:
                challenger, challenger_since = loudest["id"], s["t"]
            elif s["t"] - challenger_since >= 1.0:
                current_id, challenger = loudest["id"], None
        else:
            challenger = None
        f = by_id[current_id]
        unsafe+=f["w"]>crop_w_norm*.85 or f["cy"]-f.get("h",0)/2<.043
        targets.append((s["t"], f["cx"], f["cy"], s["cut"]))
    # Smooth into a 10 Hz camera path with a dead zone; snap on scene cuts.
    path: list[list[float]] = []
    cx, cy = 0.5, 0.45
    first = next(((x, y) for _, x, y, _ in targets if x is not None), None)
    if first:
        cx, cy = first
    ti = 0
    tx, ty = cx, cy
    n = int(dur * PATH_HZ) + 1
    tau = 0.45
    alpha = 1 - math.exp(-1 / (PATH_HZ * tau))
    for k in range(n):
        t = k / PATH_HZ
        snap = False
        while ti < len(targets) and targets[ti][0] <= t:
            _, x, y, cut = targets[ti]
            if x is not None:
                tx, ty = x, y
                if cut:
                    snap = True
            ti += 1
        if snap:
            cx, cy = tx, ty
        else:
            if abs(tx - cx) > 0.04:  # dead zone: ignore small head movements
                cx += max(-.024,min(.024,(tx - cx) * alpha))
            if abs(ty - cy) > 0.05:
                cy += (ty - cy) * alpha
        path.append([round(t, 2), round(cx, 4), round(cy, 4)])
    # Validate the actual smoothed window, including edge clamping and speaker switches.
    missed=0
    for s in samples:
        if not s["faces"]:
            continue
        x,_=center_for(path,s["t"])
        left=min(max(0,x-crop_w_norm/2),1-crop_w_norm)
        if not any(left<=f["cx"]-f["w"]/2 and left+crop_w_norm>=f["cx"]+f["w"]/2 for f in s["faces"]):
            missed+=1
    # Two persistent participants who cannot fit side by side. Use stable vertical
    # panels only if both heads (plus margin) fit in their own half throughout.
    pair=[sorted(s["faces"],key=lambda f:f["cx"]) for s in samples if len(s["faces"])==2]
    panels=[]
    if pair and len(pair)>=.92*len(samples) and aspect<.65 and W>H and any(
            right["cx"]-left["cx"]>crop_w_norm*.8 for left,right in pair):
        panel_h=min(1,W*.5/(2*aspect*H))
        for index in (0,1):
            lane=[f[index] for f in pair]
            upper=min(f["cy"]-f["h"]/2 for f in lane)
            lower=max(f["cy"]+f["h"]/2 for f in lane)
            top=max(0,min(upper-.174,1-panel_h))
            if lower>top+panel_h-.02 or any(abs(f["cx"]-(.25+.5*index))+f["w"]/2>.249 for f in lane):
                panels=[]
                break
            panels.append(round(top,5))
    return {"panels":panels,"unsafe":missed>with_face*.04 or unsafe>with_face*.15 or uncertain>with_face*.55,
            "zoom_safe":not (unsafe or multi or missed) and with_face>=.87*len(samples),
            "multi":multi,"lowest":lowest,"path": path, "face_ratio": round(with_face / max(1, len(samples)), 3), "samples": len(samples),
            "detector": faces.backend_name()}


def center_for(path: list[list[float]], t: float) -> tuple[float, float]:
    if not path:
        return 0.5, 0.5
    k = int(min(len(path) - 1, max(0, round(t * PATH_HZ))))
    return path[k][1], path[k][2]
