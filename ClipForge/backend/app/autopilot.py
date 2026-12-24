"""Autopilot runs: paste a link (or a file path) and get finished, organized clips.

A run is a detached process of the same pipeline Claude uses (scripts/autoclip.py, which switches to
scripts/liveclip.py for streams that are still live). It drives this API like the UI does, so every
project/clip/export it makes is visible in the app. Runs are detached so they keep going when the
browser is closed; their state lives in data/autopilot/runs.json and their logs next to it.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import psutil

from . import db, jobs, quick
from .config import DATA_DIR, ROOT_DIR

RUN_DIR = DATA_DIR / "autopilot"
RUNS_FILE = RUN_DIR / "runs.json"
SCRIPTS = ROOT_DIR / "scripts"
_lock = threading.RLock()

NO_WINDOW = 0x08000000
NEW_GROUP = 0x00000200
BREAKAWAY = 0x01000000  # leave a parent job object if there is one (keeps runs alive independently)


def _load() -> dict[str, dict]:
    try:
        return json.loads(RUNS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(runs: dict[str, dict]) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = RUNS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(runs, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(RUNS_FILE)


def run_alive(run: dict) -> bool:
    """A recycled Windows PID must never be treated as an old run."""
    try:
        proc = psutil.Process(run["pid"])
        return proc.create_time() == run.get("created") and str(SCRIPTS / "autoclip.py") in proc.cmdline()
    except (KeyError, psutil.Error):
        return False


def start(source: str, options: dict | None = None, *, config: dict | None = None, resume: str = "", original: str = "") -> dict:
    source = source.strip().strip('"')
    options = options or {}
    with _lock:
        runs = _load()
        for r in runs.values():  # never run the same source twice at the same time
            if (r["source"] == source or (config and quick.video_id(source) and quick.video_id(r["source"]) == quick.video_id(source))) and run_alive(r):
                return describe(r)
        rid = uuid.uuid4().hex[:10]
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        log_path = RUN_DIR / f"{rid}.log"
        cmd = [sys.executable, "-I", str(SCRIPTS / "autoclip.py"), "run", source]
        if options.get("gaming") is True:
            cmd.append("--gaming")
        elif options.get("gaming") is False:
            cmd.append("--no-gaming")
        if options.get("count"):
            cmd += ["--count", str(int(options["count"]))]
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        if config:
            env.update(CLIPSCOUT_OPTIONS=json.dumps(config), CLIPSCOUT_RUN=rid, CLIPSCOUT_RESUME=resume)
        logf = log_path.open("ab")
        flags = NO_WINDOW | NEW_GROUP if os.name == "nt" else 0
        posix = {} if os.name == "nt" else {"start_new_session": True}  # own process group, survives the API
        try:
            proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                    env=env, creationflags=flags | (BREAKAWAY if os.name == "nt" and not os.getenv("CLIPSCOUT_DESKTOP") else 0), **posix)
        except OSError:  # breakaway not permitted by the parent job: start normally
            proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                    env=env, creationflags=flags)
        finally:
            logf.close()
        run = {"id": rid, "source": source, "pid": proc.pid, "created": psutil.Process(proc.pid).create_time(), "status": "running", "started_at": time.time(),
               "ended_at": None, "options": options, "stopped": False}
        if config:
            run.update(config=config, video_id=quick.video_id(source), original=original or source, project_id=resume)
        runs[rid] = run
        _save(runs)
    return describe(run)


def stop(rid: str) -> dict | None:
    with _lock:
        runs = _load()
        r = runs.get(rid)
        if not r:
            return None
        if run_alive(r):
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(r["pid"]), "/T", "/F"], capture_output=True,
                               creationflags=NO_WINDOW)
            else:
                import signal
                try:
                    os.killpg(os.getpgid(int(r["pid"])), signal.SIGTERM)
                except OSError:
                    try:
                        os.kill(int(r["pid"]), signal.SIGTERM)
                    except OSError:
                        pass
        if r.get("project_id"):
            for job in db.query("jobs", "project_id=?", [r["project_id"]]):
                if job["kind"] == "process" or job["payload"].get("run_id") == rid:
                    jobs.cancel(job["id"])
        r["stopped"] = True
        _save(runs)
    return describe(r)


def attach(rid: str, pid: str) -> bool:
    with _lock:
        runs = _load()
        if rid not in runs or not run_alive(runs[rid]) or runs[rid]["stopped"]:
            return False
        runs[rid]["project_id"] = pid
        _save(runs)
        return True


def forget_clip(rid: str, filename: str) -> bool:
    with _lock:
        runs = _load()
        r = runs.get(rid)
        if not r or run_alive(r):
            return False
        d = describe(r, True)
        clip = next((c for c in d["clips"] if c["file"] == filename), None)
        if not clip:
            return False
        # Remove from the project and library, leaving exported files untouched.
        if clip["clip_id"] and d.get("project_id"):
            for table in ("exports", "clips"):
                key = "clip_id" if table == "exports" else "id"
                db.execute(f"DELETE FROM {table} WHERE {key}=? AND project_id=?", [clip["clip_id"], d["project_id"]])
        r.setdefault("removed", []).append(filename)
        _save(runs)
        return True


def remove(rid: str) -> bool:
    with _lock:
        runs = _load()
        r = runs.get(rid)
        if not r or run_alive(r):
            return False
        runs.pop(rid)
        _save(runs)
    (RUN_DIR / f"{rid}.log").unlink(missing_ok=True)
    return True


def get(rid: str) -> dict | None:
    return _load().get(rid)


def _parse_log(text: str) -> dict:
    out: dict = {"live": "switching to live mode" in text or "Stream: " in text}
    m = re.search(r"(?:Video|Stream): (.+?) \| ", text)
    if m:
        out["title"] = m.group(1).strip()
    for pat in (r"\| output (.+)$", r"Exporting \d+ clips .*?-> (.+)$", r"DONE: \d+ clips in (.+?)(?: \| total.*)?$"):
        ms = re.findall(pat, text, re.M)
        if ms:
            out["folder"] = ms[-1].strip()
    if "STREAM ENDED" in text:
        out["stream_ended"] = True
    m = re.findall(r"^SUMMARY_JSON (.+)$", text, re.M)
    if m:
        try:
            out["summary"] = json.loads(m[-1])
        except ValueError:
            pass
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("SUMMARY_JSON")]
    meaningful = [ln for ln in lines if re.match(r"^\d\d:\d\d:\d\d ", ln)]
    out["phase"] = meaningful[-1][9:] if meaningful else (lines[-1] if lines else "Starting…")
    out["tail"] = lines[-12:]
    errs = [ln for ln in lines if "Error" in ln or "error" in ln or "failed" in ln.lower()]
    out["last_error"] = errs[-1] if errs else None
    return out


def describe(r: dict, with_clips: bool = False) -> dict:
    log_path = RUN_DIR / f"{r['id']}.log"
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    info = _parse_log(text)
    alive = run_alive(r)
    summary = info.get("summary") or {}
    delivered = {c["file"] for c in summary.get("list", []) if c.get("file")}
    if alive:
        status = "running"
    elif r.get("stopped"):
        status = "stopped"
    elif (info.get("summary") or {}).get("clips") or re.search(r"^\S+ DONE: [1-9]", text, re.M):
        status = "completed"
    else:
        status = "failed"
    folder = Path(info["folder"]).resolve() if info.get("folder") else None
    config = r.get("config") or {}
    output_root = Path(config.get("output") or Path.home() / "Videos" / "Clipped Videos").resolve()
    if folder and output_root not in folder.parents:
        folder = None
    clips = []
    if folder and folder.is_dir():
        for mp4 in sorted(folder.glob("clip_*.mp4")):
            if delivered and mp4.name not in delivered:
                continue
            if mp4.name in r.get("removed", []) or mp4.is_symlink() or not mp4.is_file():
                continue
            meta = {}
            mj = folder / "metadata" / f"{mp4.stem}.json"
            try:
                meta = json.loads(mj.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            clips.append({"file": mp4.name, "clip_id": meta.get("clipforge_clip_id"),
                          "analysis":meta.get("analysis"),"alternative":meta.get("shorts_title"),
                          "score": meta.get("ranking_score"), "reason": meta.get("why_selected"),
                          "end": meta.get("source_end_seconds"), "title": meta.get("title") or mp4.stem,
                          "duration": meta.get("duration_seconds"), "at": meta.get("source_start"),
                          "at_seconds": meta.get("source_start_seconds"), "hook": meta.get("hook"),
                          "hashtags": meta.get("hashtags") or [], "category": meta.get("category"),
                          "description": meta.get("description"),
                          "thumb": f"thumbnails/{mp4.stem}.jpg" if (folder / "thumbnails" / f"{mp4.stem}.jpg").exists() else None,
                          "size": mp4.stat().st_size})
    out = {"id": r["id"], "source": r["source"], "status": status, "live": info["live"],
           "stream_ended": info.get("stream_ended", False), "title": (info.get("summary") or {}).get("title") or info.get("title") or r["source"],
           "phase": info["phase"], "folder": str(folder) if folder else None, "clip_count": len(clips),
           "started_at": r["started_at"], "ended_at": r.get("ended_at"), "summary": info.get("summary"),
           "error": (info.get("last_error") or info["phase"]) if status == "failed" else None}
    pid = r.get("project_id") or (info.get("summary") or {}).get("project_id")
    project = db.get("projects", pid) if pid else None
    out.update(project_id=pid if project else None, video_id=r.get("video_id") or quick.video_id(r["source"]),
               original=r.get("original", r["source"]), config=config, missing=max(0,
               (info.get("summary") or {}).get("clips", 0) - len(clips) - len(r.get("removed", []))))
    if project:
        meta = project["meta"]
        out.update(title=project["name"], channel=meta.get("uploader"), duration=project["duration"] or meta.get("duration"),
                   has_thumb=bool(project.get("thumbnail_path") and Path(project["thumbnail_path"]).is_file()),
                   thumbnail=meta.get("thumbnail"),ai=project["analysis"].get("ai"),device=project["analysis"].get("whisper_device"))
    if status == "running":
        progress(out, project, info)
    if status != "running" and not r.get("ended_at"):
        ended = log_path.stat().st_mtime if log_path.is_file() else time.time()
        with _lock:
            runs = _load()
            if r["id"] in runs:
                runs[r["id"]]["ended_at"] = ended
                runs[r["id"]]["error"] = out["error"]
                runs[r["id"]]["status"] = status
                _save(runs)
        out["ended_at"] = ended
    if with_clips and project:
        valid = {c["id"] for c in db.query("clips", "project_id=?", [pid])}
        for c in clips:
            if c["clip_id"] not in valid:
                c["clip_id"] = None
    if with_clips:
        out["clips"] = sorted(clips, key=lambda c: (c["at_seconds"] is None, c["at_seconds"] or 0, c["file"]))
        out["log_tail"] = info["tail"]
    return out


def progress(out: dict, project: dict | None, info: dict) -> None:
    """Report measured progress in the current job. QC completion is counted separately."""
    out.update(stage="Preparing video", progress=None)
    if not project:
        return
    pid = project["id"]
    rows = db.query("jobs", "project_id=?", [pid], order="created_at DESC")
    renders = [j for j in rows if j["payload"].get("run_id") == out["id"]]
    process = next((j for j in rows if j["kind"] == "process"), None)
    if process:
        info["tail"].extend(line for line in process["log"].splitlines()
                            if re.search(r"\[(?:importing|extracting_audio|transcribing|analyzing|finding_moments|generating_clips)\]", line))
    out["analysis_complete"] = bool(process and process["status"] == "completed")
    active = next((j for j in renders if j["status"] == "rendering"), None)
    if renders or (process and process["status"] == "completed"):
        out["total"] = db.scalar("SELECT COUNT(*) FROM clips WHERE project_id=? AND status!='rejected'", [pid])
        out["stage"] = "Finalizing exports" if renders else "Selecting highlights"
        if not active:
            active = next((j for j in renders if j["status"] == "queued"), None)
    else:
        active = process
    if not active:
        return
    op = active["operation"] or ""
    stages = {"importing": "Retrieving video", "extracting_audio": "Extracting audio",
              "transcribing": "Transcribing speech", "analyzing": "Analysing content",
              "finding_moments": "Finding best moments", "generating_clips": "Selecting highlights",
              "queued": "Waiting in queue", "rendering": "Rendering clips"}
    stage = stages.get(active["status"], out["stage"])
    if "Tracking faces" in op or "Preparing render" in op:
        stage = "Smart cropping"
    if "Generating captions" in op:
        stage = "Generating captions"
    if "NVENC" in op or "x264" in op:
        out["device"] = "GPU · NVENC" if "NVENC" in op else "CPU · x264"
    elif active["status"] == "transcribing":
        from .hardware import runtime_status
        out["device"] = runtime_status.get("whisper_device")
    out.update(stage=stage, phase=op, progress=active["progress"] or None,
               eta=active.get("eta") if active["status"] == "rendering" and active["progress"] > .3 else None)
    info["tail"].extend((active.get("log") or "").splitlines()[-8:])


def list_runs(with_clips: bool = False) -> list[dict]:
    runs = sorted(_load().values(), key=lambda r: -r["started_at"])
    return [describe(r, with_clips) for r in runs]


def file_path(rid: str, rel: str) -> Path | None:
    r = get(rid)
    if not r:
        return None
    d = describe(r)
    if not d.get("folder"):
        return None
    base = Path(d["folder"]).resolve()
    p = (base / rel).resolve()
    if base not in p.parents or p.suffix.lower() not in (".mp4", ".jpg", ".txt", ".json"):
        return None
    return p if p.is_file() else None
