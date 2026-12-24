"""Desktop preferences, health, maintenance and one durable, approval-only scheduler."""

import importlib.util
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Literal

import httpx
import psutil
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import autopilot, db, hardware, quick, settings_store
from .config import DATA_DIR, MODELS_DIR, PROJECTS_DIR, ROOT_DIR, TMP_DIR
from .pipeline import reviewer, transcribe

router = APIRouter(prefix="/api/studio")
guard = threading.RLock()
halt = threading.Event()
wake = threading.Event()
scheduler = None
HOME = DATA_DIR.parent
download = {"state": "idle", "bytes": 0, "size": 1107409472}
pause = threading.Event()
notice = ""
api_state = "Not checked"
next_search = 0
active_state = "stopped"


def acquire():
    handle = (DATA_DIR / ".studio.lock").open("ab")
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("This workspace is open. Close the other ClipScout process first.") from exc
    return handle


class Prefs(BaseModel):
    profile: Literal["fast", "balanced", "quality"] = "balanced"
    niche: str = Field(default="Education", min_length=1, max_length=90)
    output: str = ""
    discovery: bool = False
    setup: bool = False
    interval: int = Field(default=180, ge=30, le=1440)
    model_dir: str = ""


def preferences():
    raw = db.scalar("SELECT value FROM preferences WHERE id='studio'")
    p = Prefs.model_validate_json(raw) if raw else Prefs()
    p.output = p.output or str(Path(os.environ.get("CLIPSCOUT_VIDEOS", Path.home() / "Videos")) / "ClipScout AI")
    return p.model_dump()


def busy():
    return bool(
        db.scalar("SELECT 1 FROM jobs WHERE status NOT IN ('completed','failed','cancelled') LIMIT 1")
        or any(autopilot.run_alive(r) for r in autopilot._load().values())
    )


@router.get("/status")
def status():
    return {
        "state": active_state,
        "busy": busy(),
        "scheduler": bool(scheduler and scheduler.is_alive()),
        "preferences": preferences(),
        "notice": notice,
        "download": dict(download),
        "qwen": reviewer.MODEL.is_file() and reviewer.MODEL.stat().st_size == download["size"],
        "youtube": bool(settings_store.load()["ai"].get("youtube_api_key")),
        "api": api_state,
    }


@router.post("/preferences")
def configure(patch: dict):
    global next_search
    with guard:
        old = preferences()
        try:
            p = Prefs.model_validate({**old, **patch})
            p.output = quick.Options(output=p.output).output or str(
                Path(os.environ.get("CLIPSCOUT_VIDEOS", Path.home() / "Videos")) / "ClipScout AI"
            )
            p.model_dir = quick.Options(output=p.model_dir).output
        except ValueError as ex:
            raise HTTPException(422, "Check your folder, niche and schedule.") from ex
        if p.discovery and not settings_store.load()["ai"].get("youtube_api_key"):
            raise HTTPException(422, "Save a YouTube Data API key first, or turn off discovery.")
        if old["model_dir"] != p.model_dir:
            if busy() or download["state"] == "downloading":
                raise HTTPException(409, "Finish active jobs before changing model storage.")
            set_model(p.model_dir)
        if old["niche"] != p.niche or old["discovery"] != p.discovery:
            next_search = 0
        db.execute("INSERT OR REPLACE INTO preferences VALUES('studio',?)", [p.model_dump_json()])
        wake.set()
        return p


def set_model(path):
    reviewer.MODEL = (Path(path) / "ClipScout Models" if path else MODELS_DIR / "scout") / "Qwen3-1.7B-Q4_K_M.gguf"


@router.get("/queue")
def queue():
    return [dict(row) for row in db.conn().execute("SELECT * FROM agent ORDER BY added DESC LIMIT 500")]


class Action(BaseModel):
    action: Literal["start", "pause", "resume", "stop", "add", "retry", "dismiss", "discover"]
    source: str = ""
    authorized: bool = False


def set_state(value):
    global active_state
    db.execute("INSERT OR REPLACE INTO preferences VALUES('state',?)", [value])
    active_state = value


@router.post("/agent")
def command(body: Action):
    global next_search
    op = body.action
    with guard:
        if op in ("start", "resume", "pause", "stop"):
            set_state({"pause": "paused", "stop": "stopped"}.get(op, "running"))
            if op == "stop":
                for r in db.conn().execute("SELECT * FROM agent WHERE status='running'").fetchall():
                    if r["run"] and autopilot.run_alive(autopilot.get(r["run"]) or {}):
                        autopilot.stop(r["run"])
                        db.execute("UPDATE agent SET status='stopped',message='Stopped by you' WHERE id=?", [r["id"]])
        elif op == "discover":
            if not preferences()["discovery"] or not status()["youtube"]:
                raise HTTPException(422, "Enable YouTube discovery and save an API key in Settings.")
            next_search = 0
            if active_state != "running":
                raise HTTPException(409, "Start the agent before searching.")
        else:
            try:
                url, vid = quick.youtube(body.source)
            except ValueError as ex:
                raise HTTPException(422, str(ex)) from ex
            row = db.get("agent", vid)
            if op == "dismiss":
                if row and row["status"] in ("review", "queued", "failed", "stopped"):
                    db.execute("UPDATE agent SET status='dismissed' WHERE id=?", [vid])
            else:
                if not body.authorized:
                    raise HTTPException(422, "Approve use of this video first.")
                if row and row["status"] in ("completed", "running", "queued", "skipped"):
                    raise HTTPException(409, "This video is already queued or completed.")
                cached = quick.cached(vid)
                title = (cached or {}).get("name") or (row or {}).get("title") or vid
                db.execute(
                    "INSERT OR REPLACE INTO agent(id,title,status,run,added) VALUES(?,?,?,?,?)",
                    [vid, title, "queued", row["run"] if row and op == "retry" else "", time.time()],
                )
        wake.set()
        return {"state": active_state}


def discover(p):
    global api_state
    key = settings_store.load()["ai"].get("youtube_api_key")
    if not key:
        api_state = "Key missing"
        return
    try:
        response = httpx.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={"part": "snippet", "type": "video", "maxResults": 10, "q": p["niche"], "order": "viewCount"},
            headers={"X-Goog-Api-Key": key},
            timeout=15,
            trust_env=False,
        )
        response.raise_for_status()
        for item in response.json()["items"]:
            vid = item["id"]["videoId"]
            if re.fullmatch(r"[\w-]{11}", vid, re.ASCII):
                db.execute(
                    "INSERT OR IGNORE INTO agent(id,title,status,added) VALUES(?,?,?,?)",
                    [vid, item["snippet"]["title"][:200], "review", time.time()],
                )
        api_state = "Connected"
    except (httpx.HTTPError, ValueError, KeyError):
        api_state = "Search failed. Check internet, API key and quota."


def tick():
    global notice, next_search
    p = preferences()
    now = time.time()
    with guard:
        notice = ""
        for r in db.conn().execute("SELECT * FROM agent WHERE status='running'").fetchall():
            job = autopilot.get(r["run"])
            run = autopilot.describe(job) if job else {}
            if run.get("status") == "running":
                return
            ok = run.get("status") == "completed" and run["clip_count"] > 0
            blocked = bool(
                re.search(
                    r"403|forbidden|private|restricted|sign in|DRM|permission|unavailable",
                    str(run.get("error") or ""),
                    re.I,
                )
            )
            state = "completed" if ok else "queued" if r["attempts"] < 2 and not blocked else "failed"
            db.execute(
                "UPDATE agent SET status=?,message=?,next=?,title=? WHERE id=?",
                [
                    state,
                    "" if ok else "Retry scheduled" if state == "queued" else "Open History for details",
                    now + 60,
                    run.get("title", r["title"]),
                    r["id"],
                ],
            )
        if active_state != "running":
            return
        row = (
            db.conn()
            .execute("SELECT * FROM agent WHERE status='queued' AND next<=? ORDER BY added LIMIT 1", [now])
            .fetchone()
        )
        if row:
            if busy():
                notice = "Waiting for the current job"
                return
            if psutil.virtual_memory().available < 3 * 1024**3 or shutil.disk_usage(DATA_DIR).free < 2 * 1024**3:
                notice = "Waiting for 3 GB free memory and 2 GB disk space"
                return
            vid = row["id"]
            if any(
                r["video_id"] == vid and r["status"] == "completed" and r["clip_count"] for r in autopilot.list_runs()
            ):
                db.execute("UPDATE agent SET status='skipped',message='Already in History' WHERE id=?", [vid])
                return
            try:
                opts = quick.Options(profile=p["profile"], output=p["output"])
                quick.check_storage(opts)
                previous = autopilot.get(row["run"]) if row["run"] else None
                pid = (previous or {}).get("project_id") or ""
                if pid and not (db.get("projects", pid) or {}).get("media_path") and quick.cached(vid):
                    pid = ""
                run = autopilot.start(
                    "https://www.youtube.com/watch?v=" + vid,
                    config=opts.model_dump(),
                    resume=pid if pid and db.get("projects", pid) else "",
                )
                db.execute(
                    "UPDATE agent SET status='running', attempts=attempts+1, run=?, message='' WHERE id=?",
                    [run["id"], vid],
                )
            except (ValueError, OSError):
                db.execute(
                    "UPDATE agent SET status='failed',message='Check storage and output folder' WHERE id=?", [vid]
                )
            return
    if p["discovery"] and now >= next_search:
        next_search = now + 60 * p["interval"]
        discover(p)


def loop():
    global notice
    last = time.monotonic()
    while not halt.is_set():
        try:
            tick()
            if busy():
                last = time.monotonic()
            elif time.monotonic() - last > 45:
                transcribe.unload()
                last = time.monotonic()
        except Exception as ex:
            notice = f"Scheduler error ({type(ex).__name__}). Run diagnostics."
            halt.wait(8)
        wake.wait(3)
        wake.clear()


def begin():
    global scheduler, active_state
    active_state = "stopped"
    halt.clear()
    set_model(preferences()["model_dir"])
    if db.scalar("SELECT value FROM preferences WHERE id='state'") in ("running", "paused"):
        set_state("paused")
    legacy = settings_store.SETTINGS_PATH
    if legacy.is_file() and os.name == "nt":
        try:
            raw = json.loads(legacy.read_text(encoding="utf8"))
        except ValueError:
            legacy.replace(legacy.with_name(f"settings-invalid-{time.time_ns()}.json"))
            raw = {}
        if any(
            raw.get(section, {}).get(k) and not raw[section][k].startswith("dpapi:")
            for section, k in settings_store.SECRET_KEYS
        ):
            settings_store.save({})
    if os.getenv("CLIPSCOUT_LOGIN_AGENT") == "1":
        set_state("running")
    scheduler = threading.Thread(target=loop, daemon=True, name="agent")
    scheduler.start()


def shutdown():
    halt.set()
    wake.set()
    if scheduler:
        scheduler.join(timeout=2)


@router.post("/model/{action}")
def model(action: Literal["download", "pause"]):
    def work():
        try:
            spec = importlib.util.spec_from_file_location("installer", ROOT_DIR / "scripts/scout_model.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            m.DIR = reviewer.MODEL.parent
            m.HOME = HOME
            m.install(lambda n: download.update(bytes=n), pause)
            download.update(state="verified", bytes=m.SIZE)
        except InterruptedError:
            download.update(state="paused")
        except Exception as ex:
            download.update(state=f"Failed ({type(ex).__name__}). Check internet and disk space, then retry.")

    with guard:
        if action == "pause":
            pause.set()
        elif download["state"] != "downloading":
            if not settings_store.load()["privacy"]["allow_model_downloads"]:
                raise HTTPException(409, "Allow downloads under Privacy first.")
            pause.clear()
            download.update(state="downloading", bytes=0)
            threading.Thread(target=work, daemon=True).start()
        return download


def owned(file, root):
    return file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root.resolve())


def candidates():
    for project in db.query("projects", "source_type='youtube' AND status='ready'"):
        folder = PROJECTS_DIR / project["id"]
        f = Path(project.get("media_path") or "")
        if (
            quick.video_id(project.get("source_url") or "")
            and not project["meta"].get("original_filename")
            and owned(f, PROJECTS_DIR)
            and f.parent == folder
            and f.stem == "source"
            and f.suffix in (".mp4", ".webm", ".mkv")
        ):
            yield project, f


@router.get("/storage")
def storage():
    result = dict.fromkeys(
        ["Downloads", "Exports", "Models", "Temporary", "Transcripts", "Analysis", "Database", "Logs"], 0
    )
    seen = set()

    def count(file, name):
        try:
            stat = file.stat()
            key = (stat.st_dev, stat.st_ino)
            if key not in seen:
                result[name] += stat.st_size
                seen.add(key)
        except OSError:
            pass

    for root, label in [
        (TMP_DIR, "Temporary"),
        (HOME / "logs", "Logs"),
        (MODELS_DIR, "Models"),
        (DATA_DIR / "exports", "Exports"),
        (ROOT_DIR / "speech", "Models"),
        (PROJECTS_DIR, "Analysis"),
    ]:
        for f in root.rglob("*"):
            if owned(f, root):
                k = label
                if label == "Analysis":
                    if f.stem == "source":
                        k = "Downloads"
                    elif f.name == "transcript.json" or "chunks" in f.parts:
                        k = "Transcripts"
                count(f, k)
    for f in DATA_DIR.glob("*.db*"):
        count(f, "Database")
    for f in autopilot.RUN_DIR.glob("*.log"):
        count(f, "Logs")
    if reviewer.MODEL.is_file():
        count(reviewer.MODEL, "Models")
    for run in autopilot.list_runs(True):
        for clip in run.get("clips", []):
            if run.get("folder"):
                count(Path(run["folder"]) / clip["file"], "Exports")
    return {
        "usage": result,
        "free": shutil.disk_usage(DATA_DIR).free,
        "sources": [{"id": p["id"], "title": p["name"]} for p, _ in candidates()],
    }


@router.post("/cleanup")
def clean(body: dict):
    with guard:
        if not body.get("confirmed") or busy() or active_state == "running" or download["state"] == "downloading":
            raise HTTPException(409, "Confirm removal and pause all processing first.")
        kind = body.get("kind")
        files = []
        if kind == "temporary":
            files = [
                f
                for f in TMP_DIR.glob("render_*/*")
                if owned(f, TMP_DIR)
                and f.suffix in (".ass", ".mp4", ".txt")
                and time.time() - f.stat().st_mtime > 86400
            ]
        elif kind == "cache":
            files = [f for f in PROJECTS_DIR.glob("*/clips/*/track_*.json") if owned(f, PROJECTS_DIR)]
        elif kind == "model":
            from hashlib import file_digest

            with reviewer.MODEL.open("rb") as f:
                if (
                    file_digest(f, "sha256").hexdigest()
                    != "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897"
                ):
                    raise HTTPException(409, "Unrecognized model. No changes made.")
            files = [reviewer.MODEL]
        elif kind == "source":
            for p, f in candidates():
                if (
                    p["id"] == body.get("id")
                    and db.scalar("SELECT count(*) FROM projects WHERE media_path=? OR source_path=?", [str(f), str(f)])
                    == 1
                ):
                    files.append(f)
        else:
            raise HTTPException(422, "Unknown cleanup option.")
        for file in files:
            file.unlink()
        return {"removed": len(files)}


@router.get("/diagnostics")
def diagnostics():
    hw = hardware.detect()
    cfg = settings_store.load()
    ai = cfg["ai"]
    ollama = "Not selected"
    if ai.get("provider") == "ollama":
        ollama = "Unavailable"
        host = ai["ollama_url"].rstrip("/")
        if re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):[0-9]{1,5}", host):
            try:
                if httpx.get(host + "/api/tags", trust_env=False, timeout=2).is_success:
                    ollama = "Connected"
            except httpx.HTTPError:
                pass
    model, device, compute = transcribe._resolve(cfg["transcription"])
    local = (MODELS_DIR / model / "model.bin").exists() or (
        model == "small" and (ROOT_DIR / "speech/small/model.bin").exists()
    )
    return {
        "Backend": "Online",
        "Database": db.scalar("PRAGMA quick_check"),
        "Scheduler": "Ready" if scheduler and scheduler.is_alive() else "Stopped",
        "FFmpeg": (hw["ffmpeg"]["version"] or "Missing")[:45],
        "FFprobe": (hw["ffprobe"]["version"] or "Missing")[:45],
        "Whisper": model + " · " + device + " " + compute + (" · on disk" if local else " · check download"),
        "Local review": "Qwen ready" if reviewer.available() else "Local rules available",
        "GPU": ", ".join(hw["gpu_names"]) or "CPU only",
        "CUDA": "Available" if hw["cuda"]["available"] else "CPU fallback",
        "Encoder": hw["recommended"]["video_encoder"],
        "Ollama": ollama,
        "YouTube": api_state if ai.get("youtube_api_key") else "No key · manual queue available",
        "Free disk": f"{shutil.disk_usage(DATA_DIR).free / 1024**3:.1f} GB",
        "CPU": hw["cpu"]["name"],
        "RAM": f"{hw['ram']['total_gb']} GB",
    }
