"""ClipForge Autopilot: URL or video file -> finished, organized, quality-checked vertical clips.

Drives the running ClipForge Studio through its local REST API (the same one the UI uses), so
everything also shows up in the app at http://localhost:3000.

    python scripts/autoclip.py run <url-or-file> [options]      analyze + export in one go
    python scripts/autoclip.py analyze <url-or-file> [options]  stop after clip detection (for review)
    python scripts/autoclip.py export <project-id> [--edits edits.json]
    python scripts/autoclip.py status <project-id>

Output (default %USERPROFILE%/Videos/Clipped Videos):
    <Video Title>/clip_001.mp4 ...  thumbnails/  metadata/  clip_report.txt
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = f"http://127.0.0.1:{int(os.environ.get('CLIPFORGE_API_PORT', 8000))}/api"
UI_PORT = int(os.environ.get("CLIPFORGE_UI_PORT", 3000))
DATA_DIR = Path(os.environ.get("CLIPFORGE_DATA_DIR", ROOT / "data"))
STATE_DIR = DATA_DIR / "autoclip"
DEFAULT_OUT = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Videos" / "Clipped Videos"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
FINAL = {"completed", "failed", "cancelled"}

QUICK = json.loads(os.environ.get("CLIPSCOUT_OPTIONS", "{}"))
RUN_ID = os.environ.get("CLIPSCOUT_RUN")
RESUME = os.environ.get("CLIPSCOUT_RESUME")


def dimensions(opts: dict) -> tuple[int, int]:
    side = int(opts["resolution"])
    long = round(side * 16 / 9)
    return {"9:16": (side, long), "1:1": (side, side), "16:9": (long, side)}[opts["aspect"]]


GAMING_RX = re.compile(
    r"\b(gta|grand theft|gameplay|gaming|minecraft|valorant|fortnite|pubg|bgmi|free ?fire|warzone|call of duty|"
    r"\bcod\b|apex|roblox|cs2|csgo|counter[- ]strike|league of legends|dota|overwatch|rdr2|red dead|elden ring|"
    r"speedrun|let'?s play|walkthrough|playthrough|rp server|gta ?rp|\bps5\b|xbox|nintendo|steam)\b", re.I)
PODCAST_RX = re.compile(r"\b(podcast|episode|ep\.? ?\d+|interview|conversation with|ft\.|feat\.|talk show)\b", re.I)

for s in (sys.stdout, sys.stderr):
    try:
        s.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ------------------------------------------------------------------------------------ HTTP
def api(method: str, path: str, body: dict | None = None, timeout: float = 600, ok=(200,)) -> tuple[int, object]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw.decode(errors="replace")
        if e.code in ok:
            return e.code, payload
        detail = payload.get("detail") if isinstance(payload, dict) else payload
        raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {detail}") from None


def ensure_backend() -> None:
    try:
        api("GET", "/health", timeout=3)
        return
    except Exception:  # noqa: BLE001
        pass
    log("ClipForge backend not running - starting it")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    str(ROOT / "scripts" / "start.ps1"), "-NoBrowser"], cwd=ROOT, timeout=900)
    for _ in range(60):
        try:
            api("GET", "/health", timeout=3)
            return
        except Exception:  # noqa: BLE001
            time.sleep(2)
    raise SystemExit("Could not start the ClipForge backend (see the 'ClipForge API' window).")


# ---------------------------------------------------------------------------------- helpers
def hms(t: float) -> str:
    t = max(0.0, float(t))
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


def safe_folder_name(title: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title)
    s = "".join(ch for ch in s if ch.isprintable() and (ord(ch) < 0x2000 or ch.isalnum()))  # drop emoji
    s = re.sub(r"#\S+", "", s)  # hashtags in titles make ugly folder names
    s = re.sub(r"\s+", " ", s).strip(" .-|")
    if len(s) > 80:
        s = s[:81].rsplit(" ", 1)[0]  # cut on a word boundary
    return s.rstrip(" .,-|") or "Video"


def target_count(minutes: float) -> int:
    """Keep the automatic batch small enough for laptop processing."""
    return 3 if minutes < 4 else 4 if minutes < 10 else 5


def choose_settings(meta: dict, args) -> dict:
    blob = " ".join([meta.get("title") or "", " ".join(meta.get("tags") or []), " ".join(meta.get("categories") or [])])
    gaming = args.gaming if args.gaming is not None else bool(
        GAMING_RX.search(blob) or "Gaming" in (meta.get("categories") or []))
    minutes = (meta.get("duration") or 0) / 60
    if args.style:
        style = args.style
    elif gaming:
        style = "gaming"
    elif PODCAST_RX.search(blob) or "Podcasts" in (meta.get("categories") or []):
        style = "podcast"
    else:
        style = "general"
    target = {"gaming": 30, "podcast": 45, "interview": 45, "storytelling": 50}.get(style, 35)
    max_h = args.max_height or 1080
    return {"style": style, "gaming_mode": gaming, "min_duration": 20, "max_duration": 60,
            "target_duration": target, "clip_count": args.count or target_count(minutes),
            "language": args.language or "auto", "max_height": max_h, "density": "normal",
            # long videos: keyframe-only motion/scene analysis (10-100x faster decode, same moments found)
            "fast_visual": minutes > 20}


def state_path(pid: str) -> Path:
    return STATE_DIR / pid / "state.json"


def load_state(pid: str) -> dict:
    p = state_path(pid)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"project_id": pid}


def save_state(st: dict) -> None:
    p = state_path(st["project_id"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)


def wait_job(job_id: str, label: str, every: float = 15) -> dict:
    last = 0.0
    last_op = None
    while True:
        _, j = api("GET", f"/jobs/{job_id}")
        if j["status"] in FINAL:
            return j
        op = j.get("operation")
        if time.time() - last > every or op != last_op and time.time() - last > 4:
            eta = f", eta {hms(j['eta'])}" if j.get("eta") else ""
            log(f"{label}: {j['status']} {j.get('progress', 0) * 100:.0f}% - {op}{eta}")
            last, last_op = time.time(), op
        time.sleep(2)


# --------------------------------------------------------------------------------- analyze
def analyze(args) -> str:
    ensure_backend()
    t0 = time.time()
    if RESUME:
        _, project = api("GET", f"/projects/{RESUME}")
        log(f"Video: {project['name']} | resuming project {RESUME}")
        st = load_state(RESUME)
        st["resumed_at"] = t0
        save_state(st)
        if project["status"] != "ready":
            job = project.get("job")
            if not job:  # History was cleared. Preserve source media and cached stages.
                _, job = api("POST", f"/projects/{RESUME}/reprocess", {"mode": "moments"})
            elif job["status"] in ("failed", "cancelled"):
                api("POST", f"/jobs/{job['id']}/retry", {})
            result = wait_job(job["id"], "Analysis")
            if result["status"] != "completed":
                raise RuntimeError(result.get("error") or "Analysis stopped")
        st["analyze_seconds"] = round(time.time() - t0, 1)
        save_state(st)
        return RESUME
    src = args.source.strip().strip('"')
    is_file = Path(src).is_file()
    if is_file:
        _, info = api("POST", "/sources/probe-path", {"path": src})
        meta = {"title": info["name"], "duration": info["duration"]}
        source = {"type": "path", "path": info["path"], "copy": False}
        source_type = "local"
        log(f"Local file: {info['name']} ({hms(info['duration'])}, {info['width']}x{info['height']})")
    else:
        log("Reading video information")
        try:
            if QUICK:
                _, meta = api("POST", "/quick/inspect", {"source": src}, timeout=180)
            else:
                _, meta = api("POST", "/sources/inspect", {"url": src}, timeout=180)
        except RuntimeError as e:
            if QUICK or "live or upcoming" not in str(e):
                raise
            log("This is a livestream that is still running - switching to live mode (scripts/liveclip.py)")
            cmd = [sys.executable, "-I", str(Path(__file__).with_name("liveclip.py")), src]
            for flag, val in (("--out", args.out), ("--count-per-hour", None)):
                if val:
                    cmd += [flag, str(val)]
            raise SystemExit(subprocess.call(cmd)) from None
        source = {"type": "url", "url": meta["url"], "meta": meta}
        source_type = "livestream" if meta.get("was_live") else "youtube"
        log(f"Video: {meta['title']} | {meta.get('uploader')} | {hms(meta.get('duration') or 0)} | "
            f"best {meta.get('max_height')}p")
    if QUICK:
        args.out = QUICK["output"]
        if QUICK["category"] != "auto":
            args.style = QUICK["category"]
            args.gaming = args.style == "gaming"
        args.language = QUICK["language"]
    settings = choose_settings(meta, args)
    style = {}
    if QUICK:
        if meta.get("duration") and meta["duration"] < QUICK["min_duration"]:
            raise RuntimeError("Video is shorter than the minimum duration. Lower the minimum in Advanced Settings.")
        settings.update(min_duration=QUICK["min_duration"], max_duration=QUICK["max_duration"],
                        clip_count=min(settings["clip_count"], QUICK["count"]))
        settings["target_duration"] = min(QUICK["max_duration"], max(QUICK["min_duration"], settings["target_duration"]))
        style = {"preset": QUICK["preset"] if QUICK["preset"] != "off" else "bold_highlight",
                 "enabled": QUICK["preset"] != "off", "max_lines": 2,
                 "position_y": {"top": 23, "middle": 50, "bottom": 70}[QUICK["position"]]}
        if QUICK["preset"] == "bold_highlight":
            style.update(animation="pop", outline_width=5, font_size=78)
        if QUICK["preset"]=="karaoke":
            style["text_color"]="#ffffff"
        for k in ("font_size","text_color","highlight_color"):
            if QUICK.get(k):
                style[k]=QUICK[k]
        for k in ("caption_script","vocabulary","corrections","animation_strength","emphasis"):
            if k in QUICK:
                style[k]=QUICK[k]
        if QUICK.get("caption_script")=="roman" or QUICK.get("vocabulary"):
            style["uppercase"]=False
        if meta.get("cached"):
            log("Reusing a local copy of this video")
    log(f"Settings: style={settings['style']} gaming={settings['gaming_mode']} clips~{settings['clip_count']} "
        f"length {settings['min_duration']:.0f}-{settings['max_duration']:.0f}s (target {settings['target_duration']}s) "
        f"download<= {settings['max_height']}p")
    _, proj = api("POST", "/projects", {"source": source, "source_type": source_type, "settings": settings,
                                        "name": meta.get("title"), "skip_previews": True, "caption_style": style, "run_id": RUN_ID})
    pid = proj["id"]
    st = {"project_id": pid, "source": src, "title": meta.get("title"), "started_at": t0, "settings": settings,
          "out_root": str(Path(args.out) if args.out else DEFAULT_OUT)}
    save_state(st)
    log(f"Project {pid} created - open http://localhost:{UI_PORT} to watch it live")
    job = proj["job"]
    j = wait_job(job["id"], "Analysis")
    if j["status"] != "completed":
        err = (j.get("error") or "").split("\n\n")[0]
        log(f"Analysis {j['status']}: {err}")
        log("Log tail:\n  " + "\n  ".join((j.get("log") or "").strip().splitlines()[-12:]))
        raise SystemExit(2)
    _, p = api("GET", f"/projects/{pid}")
    st["analyze_seconds"] = round(time.time() - t0, 1)
    st["title"] = p["name"]
    save_state(st)
    an = p.get("analysis") or {}
    log(f"Analysis done in {hms(st['analyze_seconds'])}: {len(p['clips'])} clips | transcript {an.get('words')} words "
        f"({an.get('whisper_model')} on {an.get('whisper_device')}) | timings {an.get('timings')}")
    write_candidates(p)
    return pid


def write_candidates(p: dict) -> Path:
    rows = []
    for c in sorted(p["clips"], key=lambda c: -c["score"]):
        if c["status"] == "rejected":
            continue
        soc = c.get("social") or {}
        rows.append({"id": c["id"], "start": c["start"], "end": c["end"], "duration": c["duration"],
                     "at": f"{hms(c['start'])}-{hms(c['end'])}", "score": c["score"], "tags": c["tags"],
                     "title": c["title"], "hook": soc.get("hook"), "description": soc.get("description"),
                     "hashtags": soc.get("hashtags"), "reason": c["reason"], "transcript": c["transcript"]})
    out = STATE_DIR / p["id"] / "candidates.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"project": p["name"], "duration": p.get("duration"), "clips": rows}, indent=1,
                              ensure_ascii=False), encoding="utf-8")
    log(f"Candidates for review: {out}")
    return out


# ----------------------------------------------------------------------------------- QC
def ffprobe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,start_time,duration:format=format_name,duration",
                        "-of", "json", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
    return json.loads(r.stdout or "{}") if r.returncode == 0 else {}


def qc_clip(path: Path, expected: float, sheet: Path, size: tuple = (1080, 1920)) -> dict:
    """Decode the whole file once: corruption, black frames, silence, A/V lengths, framing."""
    issues, warnings = [], []
    if not path.exists() or path.stat().st_size < 50_000:
        return {"ok": False, "issues": ["file missing or too small"], "warnings": []}
    info = ffprobe(path)
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    aus = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    if not vs:
        return {"ok": False, "issues": ["no video stream"], "warnings": []}
    v = vs[0]
    if "mp4" not in info.get("format", {}).get("format_name", "").split(","):
        issues.append("not an MP4 container")
    if len(vs) != 1 or len(aus) > 1:
        issues.append("unexpected extra video or audio stream")
    if v.get("pix_fmt") != "yuv420p":
        issues.append(f"pixel format {v.get('pix_fmt')}")
    if v.get("codec_name") != "h264":
        issues.append(f"video codec {v.get('codec_name')}")
    if (v.get("width"), v.get("height")) != size:
        issues.append(f"resolution {v.get('width')}x{v.get('height')} (expected {size[0]}x{size[1]})")
    if not aus:
        issues.append("no audio stream")
    elif aus[0].get("codec_name") != "aac":
        issues.append(f"audio codec {aus[0].get('codec_name')}")
    try:
        fdur = float(info["format"]["duration"])
        vdur = float(v["duration"])
        adur = float(aus[0]["duration"]) if aus else 0
        vstart = float(v["start_time"])
        astart = float(aus[0]["start_time"]) if aus else 0
        num, den = v["r_frame_rate"].split("/")
        fps = float(num) / float(den)
        if (not all(map(math.isfinite, (fdur, vdur, adur, vstart, astart, fps, expected)))
                or min(fdur, vdur, fps, expected) <= 0 or (aus and adur <= 0)):
            raise ValueError
    except (KeyError, ValueError, TypeError, ZeroDivisionError, AttributeError):
        return {"ok": False, "issues": [*issues, "invalid stream timing"], "warnings": []}
    if max(abs(fdur - expected), abs(vdur - expected)) > .1:
        issues.append(f"duration {fdur:.1f}s vs expected {expected:.1f}s")
    if aus and abs(vstart - astart) > .05:
        issues.append(f"audio/video start mismatch ({vstart:.3f}s vs {astart:.3f}s)")
    if aus and max(abs(vdur - adur), abs((vstart + vdur) - (astart + adur))) > .1:
        issues.append(f"audio/video length mismatch ({vdur:.2f}s vs {adur:.2f}s)")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-v", "info", "-xerror", "-i", str(path),
                        "-vf", "blackdetect=d=0.3:pic_th=0.97:pix_th=0.08", "-af", "silencedetect=n=-50dB:d=3",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW, timeout=600)
    err = r.stderr
    decode_errors = [ln for ln in err.splitlines() if re.search(r"error|corrupt|invalid data|non-existing", ln, re.I)
                     and "blackdetect" not in ln and "silencedetect" not in ln]
    if r.returncode != 0 or decode_errors:
        issues.append(f"decode errors: {(decode_errors or [err[-200:]])[0][:150]}")
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    black_total = sum(b - a for a, b in black)
    if black_total > 0.2 * max(fdur, 1):
        issues.append(f"{black_total:.1f}s of black frames")
    elif black:
        warnings.append(f"black frames {', '.join(f'{a:.1f}-{b:.1f}s' for a, b in black[:3])}")
    sil = re.findall(r"silence_duration: ([\d.]+)", err)
    sil_total = sum(float(x) for x in sil)
    if sil_total > 0.5 * max(fdur, 1):
        issues.append(f"{sil_total:.0f}s of silence")
    elif sil_total > 0:
        warnings.append(f"{sil_total:.0f}s silent in total")
    # 4-frame contact sheet (framing / captions check)
    sheet.parent.mkdir(parents=True, exist_ok=True)
    n = 4
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(path), "-vf",
                    f"fps={n / max(fdur, 1):.5f},scale=270:-2,tile={n}x1", "-frames:v", "1", "-q:v", "4",
                    str(sheet)], capture_output=True, creationflags=NO_WINDOW, timeout=180)
    return {"ok": not issues, "issues": issues, "warnings": warnings, "duration": round(fdur, 2),
            "fps": round(fps, 2), "width": v.get("width"), "height": v.get("height"),
            "size_mb": round(path.stat().st_size / 1e6, 1)}


def link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)  # hard link: no extra disk space
    except OSError:
        with src.open("rb") as inp, dst.open("xb") as out:
            shutil.copyfileobj(inp, out)


def make_thumb(path: Path, t: float, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path),
                    "-frames:v", "1", "-q:v", "2", str(out)], capture_output=True, creationflags=NO_WINDOW, timeout=60)


def norm_tags(h) -> list[str]:
    if isinstance(h, str):
        h = h.split()
    return [t if t.startswith("#") else f"#{t}" for t in (h or []) if t]


# ---------------------------------------------------------------------------------- export
def apply_edits(pid: str, edits_path: str | None) -> None:
    if not edits_path:
        return
    edits = json.loads(Path(edits_path).read_text(encoding="utf-8"))
    items = edits.get("clips", edits) if isinstance(edits, dict) else edits
    if isinstance(items, dict):
        items = [{"id": k, **v} for k, v in items.items()]
    n = 0
    for e in items:
        cid = e.pop("id")
        body: dict = {}
        if e.get("reject"):
            body["status"] = "rejected"
        for k in ("title", "start", "end"):
            if k in e:
                body[k] = e[k]
        soc = {k: e[k] for k in ("hook", "description", "hashtags", "shorts_title", "caption") if k in e}
        if "title" in e and "shorts_title" not in soc:
            soc["shorts_title"] = (e["title"] + " #shorts")[:100]
        if soc:
            body["social"] = soc
        if "category" in e:
            body.setdefault("social", {})["category"] = e["category"]
        if body:
            api("PATCH", f"/clips/{cid}", body)
            n += 1
    log(f"Applied review edits to {n} clips")


def export_options(quality: str = "high") -> dict:
    return {"resolution": "1080", "aspect": "9:16", "quality": quality, "encoder": "auto",
            "burn_subtitles": True, "normalize_audio": True}


def render_and_check(items: list[tuple[int, dict]], folder: Path, opts: dict, on_ready=None,
                     label=lambda c: c["title"]) -> dict[int, dict]:
    """Export clips through ClipForge (parallel render lane), QC each file as soon as it lands, re-export
    failures once on CPU, link passing files into `folder` as clip_NNN.mp4 with a thumbnail.
    Returns {num: {"clip", "qc", "export_path"}}; on_ready(num, result) fires per finished clip."""
    (folder / "thumbnails").mkdir(parents=True, exist_ok=True)
    (folder / "metadata").mkdir(parents=True, exist_ok=True)

    def submit(i: int, c: dict, encoder: str | None = None) -> str:
        o = {**opts, "filename": f"clip_{i:03d}"}
        if encoder:
            o["encoder"] = encoder
        _, j = api("POST", f"/clips/{c['id']}/export", {"options": o, "keep_both": True, "run_id": RUN_ID})
        return j["id"]

    waiting = {submit(i, c): (i, c) for i, c in items}
    results: dict[int, dict] = {}
    pool = cf.ThreadPoolExecutor(max_workers=3)
    pending_qc: dict[cf.Future, tuple[int, dict, dict]] = {}
    retried: set[str] = set()
    last_log = time.time()
    unavailable_since = {}
    while waiting or pending_qc:
        for jid in list(waiting):
            try:
                _, j = api("GET", f"/jobs/{jid}", timeout=15)
                unavailable_since.pop(jid, None)
            except Exception:  # noqa: BLE001 - transient API hiccup
                if time.monotonic() - unavailable_since.setdefault(jid, time.monotonic()) > 60:
                    raise
                continue
            if j["status"] not in FINAL:
                continue
            i, c = waiting.pop(jid)
            if j["status"] == "completed":
                path = Path(j["result"]["path"])
                expected = c["end"] - c["start"] - j["result"].get("removed_seconds", 0)
                fut = pool.submit(qc_clip, path, expected,
                                  folder / "metadata" / "contact_sheets" / f"clip_{i:03d}.jpg", dimensions(opts))
                pending_qc[fut] = (i, c, j)
            elif j["status"] == "cancelled":
                raise RuntimeError("Rendering was cancelled.")
            elif c["id"] not in retried:
                retried.add(c["id"])
                log(f"clip_{i:03d} export {j['status']}: {(j.get('error') or '').splitlines()[0][:160] if j.get('error') else ''}"
                    " - retrying on CPU")
                waiting[submit(i, c, "x264")] = (i, c)
            else:
                results[i] = {"clip": c, "qc": {"ok": False, "issues": [f"export {j['status']}"], "warnings": []}}
                if on_ready:
                    on_ready(i, results[i])
        for fut in [f for f in pending_qc if f.done()]:
            i, c, j = pending_qc.pop(fut)
            qc = fut.result()
            src = Path(j["result"]["path"])
            if not qc["ok"] and c["id"] not in retried:
                retried.add(c["id"])
                log(f"clip_{i:03d} failed QC ({'; '.join(qc['issues'])}) - re-exporting on CPU")
                waiting[submit(i, c, "x264")] = (i, c)
                continue
            qc["removed_ranges"] = j["result"].get("removed_ranges", [])
            results[i] = {"clip": c, "qc": qc, "export_path": str(src)}
            if qc["ok"]:
                link_or_copy(src, folder / f"clip_{i:03d}.mp4")
                peak_rel = min(max(1.0, qc["duration"] * 0.3), qc["duration"] - 0.5)
                make_thumb(src, peak_rel, folder / "thumbnails" / f"clip_{i:03d}.jpg")
                log(f"clip_{i:03d} ready ({qc['duration']:.0f}s, {qc['size_mb']} MB) - {label(c)[:70]}")
            else:
                log(f"clip_{i:03d} REJECTED by QC: {'; '.join(qc['issues'])}")
            if on_ready:
                on_ready(i, results[i])
        if time.time() - last_log > 30 and waiting:
            log(f"... {len(results)}/{len(items)} done, {len(waiting)} rendering/queued")
            last_log = time.time()
        time.sleep(1.0)
    pool.shutdown()
    return results


def clip_record(i: int, c: dict, qc: dict, offset: float = 0.0, source_url: str | None = None) -> dict:
    """Metadata for one delivered clip; `offset` converts chunk-relative times to source/stream time."""
    soc = c.get("social") or {}
    tags = norm_tags(soc.get("hashtags"))
    a, b = offset + c["start"], offset + c["end"]
    m = {"file": f"clip_{i:03d}.mp4", "rank": i, "title": c["title"], "hook": soc.get("hook"),
         "analysis":soc.get("analysis"), "description": soc.get("description"), "hashtags": tags,
         "shorts_title": soc.get("shorts_title") or (c["title"] + " #shorts")[:100],
         "category": soc.get("category") or (c["tags"][0] if c.get("tags") else "highlight"),
         "moment_tags": c.get("tags"), "source_start": hms(a), "source_end": hms(b),
         "source_start_seconds": round(a, 2), "source_end_seconds": round(b, 2),
         "duration_seconds": qc["duration"], "resolution": f"{qc['width']}x{qc['height']}", "fps": qc["fps"],
         "size_mb": qc["size_mb"], "ranking_score": c["score"], "why_selected": c["reason"],
         "removed_ranges": qc.get("removed_ranges", []), "qc_warnings": qc["warnings"],
         "transcript": c["transcript"], "source_url": source_url,
         "clipforge_clip_id": c["id"], "clipforge_project_id": c.get("project_id")}
    return m


def write_clip_files(folder: Path, m: dict) -> None:
    stem = Path(m["file"]).stem
    (folder / "metadata" / f"{stem}.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    post = (f"TITLE: {m['title']}\nSHORTS TITLE: {m['shorts_title']}\nHOOK: {m['hook']}\n\n"
            f"DESCRIPTION:\n{m['description']}\n\n{' '.join(m['hashtags'])}\n")
    (folder / "metadata" / f"{stem}_post.txt").write_text(post, encoding="utf-8")


def export(pid: str, args) -> dict:
    ensure_backend()
    st = load_state(pid)
    st.setdefault("started_at", time.time())
    t_export = time.time()
    apply_edits(pid, getattr(args, "edits", None))
    _, p = api("GET", f"/projects/{pid}")
    if p["status"] not in ("ready",):
        raise SystemExit(f"Project is '{p['status']}', not ready for export.")
    clips = [c for c in p["clips"] if c["status"] != "rejected"]
    clips.sort(key=lambda c: -c["score"])
    # safety net against duplicates (the engine already avoids overlaps and repeated ideas)
    kept: list[dict] = []
    for c in clips:
        dup = any(min(c["end"], k["end"]) - max(c["start"], k["start"]) > 0.5 * min(c["duration"], k["duration"])
                  for k in kept)
        if not dup:
            kept.append(c)
    clips = kept
    if not clips:
        raise SystemExit("No clips to export.")

    out_root = Path(getattr(args, "out", None) or st.get("out_root") or DEFAULT_OUT)
    # Reserve a new directory atomically, including on retry and concurrent runs.
    base = safe_folder_name(p["name"])
    for k in range(1, 10000):
        folder = out_root / (base if k == 1 else f"{base} ({k})")
        try:
            folder.mkdir(parents=True)
            break
        except FileExistsError:
            continue
    else:
        raise RuntimeError("Cannot reserve a fresh output folder.")
    st["out_dir"] = str(folder)
    save_state(st)
    opts = export_options(args.quality)
    if QUICK:
        opts.update(aspect=QUICK["aspect"], resolution=QUICK["resolution"], quality=QUICK["quality"],
                    encoder={"cpu": "x264", "gpu": "nvenc", "auto": "auto"}[QUICK["device"]],
                    burn_subtitles=QUICK["preset"] != "off")
    width, height = dimensions(opts)
    log(f"Exporting {len(clips)} clips ({width}x{height} H.264/AAC) -> {folder}")
    results = render_and_check(list(enumerate(clips, 1)), folder, opts)

    st["export_seconds"] = round(time.time() - t_export, 1)
    # Do not count the hours the app was closed as processing time.
    started = st.get("resumed_at", st["started_at"]) if RESUME else st["started_at"]
    st["total_seconds"] = round(time.time() - started, 1)
    save_state(st)
    log("Finalizing exports")
    summary = write_outputs(p, folder, results, st)
    if not summary["clips"]:
        raise SystemExit("No clip passed quality control. See clip_report.txt.")
    return summary


def write_outputs(p: dict, folder: Path, results: dict[int, dict], st: dict) -> dict:
    good = {i: r for i, r in sorted(results.items()) if r["qc"]["ok"]}
    bad = {i: r for i, r in sorted(results.items()) if not r["qc"]["ok"]}
    # renumber nothing: clip numbers stay tied to rank so metadata and files always match
    all_meta = []
    src_url = st.get("source") if not Path(str(st.get("source", ""))).is_file() else None
    for i, r in good.items():
        m = clip_record(i, r["clip"], r["qc"], 0.0, src_url)
        all_meta.append(m)
        write_clip_files(folder, m)
    (folder / "metadata" / "all_clips.json").write_text(json.dumps(all_meta, indent=2, ensure_ascii=False),
                                                        encoding="utf-8")
    an = p.get("analysis") or {}
    lines = [f"CLIP REPORT - {p['name']}", "=" * 78,
             f"Source:            {st.get('source')}",
             f"Source duration:   {hms(p.get('duration') or 0)}",
             f"Source video:      {p.get('width')}x{p.get('height')} @ {p.get('fps') or 0:.0f} fps",
             f"Content style:     {(p.get('settings') or {}).get('style')}"
             f"{' (Gaming Mode)' if (p.get('settings') or {}).get('gaming_mode') else ''}",
             f"Transcription:     {an.get('whisper_model')} on {an.get('whisper_device')} ({an.get('language')})",
             f"Clips generated:   {len(good)}" + (f"  ({len(bad)} rejected by quality control)" if bad else ""),
             f"Processing time:   {hms(st.get('total_seconds') or 0)} total "
             f"(analysis {hms(st.get('analyze_seconds') or 0)}, export+QC {hms(st.get('export_seconds') or 0)})",
             f"Generated:         {time.strftime('%Y-%m-%d %H:%M')}", ""]
    for m in all_meta:
        lines += [f"{m['file']}  [{m['source_start']} - {m['source_end']}]  {m['duration_seconds']:.0f}s  "
                  f"category: {m['category']}",
                  f"    Title:    {m['title']}",
                  f"    Hook:     {m['hook']}",
                  f"    Hashtags: {' '.join(m['hashtags'])}", ""]
    for i, r in bad.items():
        lines.append(f"clip_{i:03d}  NOT DELIVERED - failed QC: {'; '.join(r['qc']['issues'])}")
    lines += ["", "Ranking scores are an internal ordering signal, not a prediction of views."]
    (folder / "clip_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {"project_id": p["id"], "title": p["name"], "folder": str(folder), "clips": len(good),
               "failed": len(bad), "source_duration": hms(p.get("duration") or 0),
               "total_seconds": st.get("total_seconds"), "analyze_seconds": st.get("analyze_seconds"),
               "export_seconds": st.get("export_seconds"),
               "list": [{"file": m["file"], "title": m["title"], "duration": m["duration_seconds"],
                         "at": f"{m['source_start']}-{m['source_end']}", "category": m["category"],
                         "warnings": m["qc_warnings"]} for m in all_meta]}
    (STATE_DIR / p["id"] / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False),
                                                      encoding="utf-8")
    log(f"DONE: {len(good)} clips in {folder} | total {hms(st.get('total_seconds') or 0)}")
    print("SUMMARY_JSON " + json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


# ------------------------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description="ClipForge Autopilot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "analyze"):
        sp = sub.add_parser(name)
        sp.add_argument("source", help="YouTube/VOD URL or a local video file path")
        g = sp.add_mutually_exclusive_group()
        g.add_argument("--gaming", dest="gaming", action="store_true", default=None)
        g.add_argument("--no-gaming", dest="gaming", action="store_false")
        sp.add_argument("--style", choices=["general", "podcast", "interview", "educational", "reaction", "business",
                                            "motivation", "storytelling", "gaming"])
        sp.add_argument("--count", type=int, help="override the automatic clip-count target")
        sp.add_argument("--language", help="force a language code, e.g. en, hi")
        sp.add_argument("--max-height", type=int, choices=[720, 1080, 1440, 2160])
        sp.add_argument("--out", help=f"output root (default {DEFAULT_OUT})")
        sp.add_argument("--quality", default="high", choices=["high", "balanced", "small"])
        sp.add_argument("--edits")
    sp = sub.add_parser("export")
    sp.add_argument("project_id")
    sp.add_argument("--edits", help="JSON review edits: [{id, title?, hook?, description?, hashtags?, reject?}]")
    sp.add_argument("--out")
    sp.add_argument("--quality", default="high", choices=["high", "balanced", "small"])
    sp = sub.add_parser("status")
    sp.add_argument("project_id")
    args = ap.parse_args()
    if QUICK:
        args.out = QUICK["output"]

    if args.cmd == "analyze":
        analyze(args)
    elif args.cmd == "run":
        pid = analyze(args)
        export(pid, args)
    elif args.cmd == "export":
        export(args.project_id, args)
    elif args.cmd == "status":
        ensure_backend()
        _, p = api("GET", f"/projects/{args.project_id}")
        print(json.dumps({"name": p["name"], "status": p["status"], "clips": len(p["clips"]),
                          "job": p.get("job"), "state": load_state(args.project_id)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
