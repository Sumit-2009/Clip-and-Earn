"""ClipForge Studio — local API server (FastAPI).

Binds to 127.0.0.1 only. CORS is limited to the local frontend and the Host
header is checked to block DNS-rebinding attacks from web pages.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from . import cuda_env

cuda_env.setup()

from . import autopilot, db, hardware, jobs, quick, settings_store  # noqa: E402
from .config import API_PORT, DATA_DIR, EXPORTS_DIR, FRONTEND_ORIGINS, PROJECTS_DIR, TMP_DIR, clip_dir, project_dir  # noqa: E402
from .pipeline import captions, importer, llm, media, moments, process, reframe, render  # noqa: E402,F401


@asynccontextmanager
async def lifespan(_app):
    from . import studio
    lock=studio.acquire()
    db.init_db()
    jobs.start_workers()
    threading.Thread(target=hardware.detect, daemon=True).start()
    studio.begin()
    try:
        yield
    finally:
        studio.shutdown()
        lock.close()


app = FastAPI(title="ClipForge Studio API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json",
              lifespan=lifespan)
from . import studio
app.include_router(studio.router)
app.add_middleware(CORSMiddleware, allow_origins=FRONTEND_ORIGINS, allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition", "Content-Range", "Accept-Ranges"])
ALLOWED_HOSTS = {f"127.0.0.1:{API_PORT}", f"localhost:{API_PORT}", "127.0.0.1", "localhost"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".ts", ".mts", ".m2ts", ".wmv", ".mpg",
              ".mpeg", ".3gp", ".ogv"}

DEFAULT_SETTINGS = {"min_duration": 20, "max_duration": 60, "target_duration": 35, "clip_count": 4,
                    "style": "general", "gaming_mode": False, "preferred_moments": [], "language": "auto",
                    "density": "normal", "max_height": 1080,
                    "fast_visual": False}


@app.middleware("http")
async def host_guard(request: Request, call_next):
    host = request.headers.get("host", "")
    if host not in ALLOWED_HOSTS:
        return JSONResponse({"detail": "Forbidden host"}, status_code=403)
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in FRONTEND_ORIGINS:
        return JSONResponse({"detail": "Forbidden origin"}, status_code=403)
    return await call_next(request)


def _404(what: str = "Not found"):
    raise HTTPException(404, what)


def _project(pid: str) -> dict:
    p = db.get("projects", pid)
    if not p:
        _404("Project not found")
    return p  # type: ignore[return-value]


def _clip(cid: str) -> dict:
    c = db.get("clips", cid)
    if not c:
        _404("Clip not found")
    return c  # type: ignore[return-value]


def _public_project(p: dict) -> dict:
    out = {k: v for k, v in p.items() if k not in ("media_path", "source_path", "proxy_path", "thumbnail_path")}
    out["has_media"] = bool(p.get("media_path") and Path(p["media_path"]).exists())
    out["has_proxy"] = bool(p.get("proxy_path") and Path(p["proxy_path"]).exists())
    out["has_thumb"] = bool(p.get("thumbnail_path") and Path(p["thumbnail_path"]).exists())
    out["source_file"] = Path(p["source_path"]).name if p.get("source_path") else None
    out["source_location"] = p.get("source_path") if p.get("source_type") != "youtube" else None
    return out


def _public_clip(c: dict, project: dict | None = None) -> dict:
    out = {k: v for k, v in c.items() if k not in ("thumbnail_path", "words")}
    out["duration"] = round(c["end"] - c["start"], 2)
    out["has_thumb"] = bool(c.get("thumbnail_path") and Path(c["thumbnail_path"]).exists())
    out["custom_words"] = bool(c.get("words"))
    cdir = PROJECTS_DIR / c["project_id"] / "clips" / c["id"]
    pv = cdir / "preview.mp4"
    out["has_preview"] = pv.exists()
    out["preview_mtime"] = int(pv.stat().st_mtime) if pv.exists() else None
    out["preview_stale"] = False
    if pv.exists() and project is not None:
        try:
            meta = json.loads((cdir / "preview.json").read_text())
            out["preview_stale"] = meta.get("sig") != render.preview_signature(c, project)
            out["preview_aspect"] = meta.get("aspect")
        except (OSError, ValueError):
            out["preview_stale"] = True
    ex = db.query("exports", "clip_id=?", [c["id"]], order="created_at DESC")
    out["exports"] = [_public_export(e) for e in ex]
    return out


def _public_export(e: dict) -> dict:
    p = Path(e["path"])
    return {**{k: v for k, v in e.items() if k != "path"}, "filename": p.name, "exists": p.exists(),
            "folder": str(p.parent)}


def _public_job(j: dict, with_log: bool = False) -> dict:
    out = {k: v for k, v in j.items() if k != "log" or with_log}
    if not with_log:
        out["log_tail"] = (j.get("log") or "").strip().splitlines()[-3:]
    return out


# ------------------------------------------------------------------------------------- system
@app.get("/api/health")
def health():
    return {"ok": True, "time": time.time()}


@app.get("/api/system")
def system():
    return hardware.detect()


@app.post("/api/system/redetect")
def redetect():
    return hardware.detect(force=True)


_storage_cache: dict[str, Any] = {"t": 0, "v": None}


def _dir_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


@app.get("/api/stats")
def stats():
    if time.time() - _storage_cache["t"] > 30:
        _storage_cache["v"] = {"projects": _dir_size(PROJECTS_DIR), "exports": _dir_size(EXPORTS_DIR),
                               "models": _dir_size(DATA_DIR / "models")}
        _storage_cache["t"] = time.time()
    du = shutil.disk_usage(DATA_DIR)
    recent = db.query("projects", order="updated_at DESC")[:6]
    return {
        "projects": db.scalar("SELECT COUNT(*) FROM projects"),
        "videos_processed": db.scalar("SELECT COUNT(*) FROM projects WHERE status='ready'"),
        "hours_processed": round((db.scalar("SELECT COALESCE(SUM(duration),0) FROM projects WHERE status='ready'") or 0) / 3600, 2),
        "clips_generated": db.scalar("SELECT COUNT(*) FROM clips"),
        "clips_selected": db.scalar("SELECT COUNT(*) FROM clips WHERE status='selected'"),
        "exports": db.scalar("SELECT COUNT(*) FROM exports"),
        "storage": {**_storage_cache["v"], "disk_free": du.free, "disk_total": du.total, "data_dir": str(DATA_DIR)},
        "recent_projects": [_with_counts(_public_project(p)) for p in recent],
        "active_jobs": [_public_job(j) for j in db.query("jobs", "status NOT IN ('completed','failed','cancelled')",
                                                          order="created_at ASC")],
    }


@app.get("/api/options")
def options():
    return {
        "caption_presets": [{"id": k, "label": captions.PRESET_LABELS[k], "style": captions.preset(k)}
                            for k in captions.PRESETS],
        "fonts": captions.FONTS, "animations": captions.ANIMATIONS,
        "styles": list(moments.STYLE_WEIGHTS.keys()),
        "dimensions": moments.DIM_LABELS,
        "moment_types": ["funny", "surprising", "opinion", "story", "educational", "emotional", "high-energy",
                         "hook", "motivational", "reaction", "rage", "clutch", "win", "fail", "jumpscare", "action",
                         "gta-action"],
        "languages": ["auto", "en", "es", "fr", "de", "it", "pt", "nl", "hi", "hinglish", "ja", "ko", "zh", "ru", "ar", "tr",
                      "pl", "sv", "id", "vi", "uk"],
        "default_project_settings": DEFAULT_SETTINGS,
        "default_edit": reframe.DEFAULT_EDIT,
        "platforms": render.PLATFORMS,
        "safe_areas": reframe.SAFE_AREAS,
        "whisper_models": ["auto", "tiny", "base", "small", "medium", "large-v3", "large-v3-turbo", "distil-large-v3"],
    }


# ----------------------------------------------------------------------------------- settings
@app.get("/api/settings")
def get_settings():
    return settings_store.public_settings()


@app.put("/api/settings")
def put_settings(patch: dict = Body(...)):
    allowed = set(settings_store.DEFAULTS)
    clean = {k: v for k, v in patch.items() if k in allowed and isinstance(v, dict)}
    settings_store.save(clean)
    if "transcription" in clean:
        from .pipeline import transcribe
        transcribe.unload()
    return settings_store.public_settings()


@app.delete("/api/settings/secret/{key}")
def delete_secret(key: str):
    settings_store.clear_secret("ai", key)
    return settings_store.public_settings()


@app.post("/api/settings/ai/test")
def ai_test():
    return llm.test_connection()


# ------------------------------------------------------------------------------------ sources
@app.post("/api/sources/inspect")
def inspect_url(body: dict = Body(...)):
    try:
        return importer.inspect(body.get("url", ""))
    except importer.ImportRefused as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/sources/probe-path")
def probe_path(body: dict = Body(...)):
    raw = (body.get("path") or "").strip().strip('"')
    p = Path(raw)
    if not raw or not p.is_file():
        raise HTTPException(422, "File not found. Paste the full path, e.g. D:\\Recordings\\stream.mkv")
    if p.suffix.lower() not in VIDEO_EXTS:
        raise HTTPException(422, f"Unsupported file type {p.suffix}.")
    try:
        info = media.probe(p)
    except media.FFmpegError as e:
        raise HTTPException(422, str(e)) from e
    return {"path": str(p.resolve()), "name": p.stem, **info}


@app.put("/api/uploads/{upload_id}")
async def upload(upload_id: str, request: Request, filename: str = Query(...)):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{6,40}", upload_id):
        raise HTTPException(400, "Bad upload id")
    ext = Path(filename).suffix.lower()
    if ext not in VIDEO_EXTS:
        raise HTTPException(422, f"Unsupported file type {ext or '(none)'}")
    d = TMP_DIR / "uploads" / upload_id
    d.mkdir(parents=True, exist_ok=True)
    dest = d / ("source" + ext)
    part = d / ("source" + ext + ".part")
    size = 0
    with part.open("wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
            size += len(chunk)
    if size == 0:
        part.unlink(missing_ok=True)
        raise HTTPException(400, "Empty upload")
    part.replace(dest)
    (d / "name.txt").write_text(filename, encoding="utf-8")
    try:
        info = media.probe(dest)
    except media.FFmpegError as e:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(422, str(e)) from e
    return {"upload_id": upload_id, "filename": filename, **info}


# ----------------------------------------------------------------------------------- projects
def _with_counts(p: dict) -> dict:
    p["clip_count"] = db.scalar("SELECT COUNT(*) FROM clips WHERE project_id=?", [p["id"]])
    p["selected_count"] = db.scalar("SELECT COUNT(*) FROM clips WHERE project_id=? AND status='selected'", [p["id"]])
    p["export_count"] = db.scalar("SELECT COUNT(*) FROM exports WHERE project_id=?", [p["id"]])
    j = db.query("jobs", "project_id=? AND kind='process'", [p["id"]], order="created_at DESC")
    p["job"] = _public_job(j[0]) if j else None
    return p


def _settings_from(body: dict) -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update({k: v for k, v in (body or {}).items() if k in DEFAULT_SETTINGS})
    s["min_duration"] = float(max(5, min(600, float(s["min_duration"]))))
    s["max_duration"] = float(max(s["min_duration"] + 3, min(900, float(s["max_duration"]))))
    s["target_duration"] = float(min(s["max_duration"], max(s["min_duration"], float(s["target_duration"]))))
    if s["clip_count"] in ("", 0, "auto"):
        s["clip_count"] = None
    if s["clip_count"] is not None:
        s["clip_count"] = int(max(1, min(100, int(s["clip_count"]))))
    if s["style"] not in moments.STYLE_WEIGHTS:
        s["style"] = "general"
    if body and body.get("quick"):
        try:
            s["quick"] = quick.Options.model_validate(body["quick"]).model_dump()
        except ValueError as exc:
            raise HTTPException(422, "Check your Quick Clip settings.") from exc
    s["gaming_mode"] = bool(s["gaming_mode"])
    return s


@app.post("/api/projects")
def create_project(body: dict = Body(...)):
    src = body.get("source") or {}
    kind = src.get("type")
    settings = _settings_from(body.get("settings") or {})
    if kind == "upload" and not re.fullmatch(r"[a-zA-Z0-9_-]{6,40}", str(src.get("upload_id") or "")):
        raise HTTPException(422, "Invalid upload identifier.")
    if kind == "url":
        try:
            importer.validate_url(src.get("url", ""))
        except importer.ImportRefused as exc:
            raise HTTPException(422, str(exc)) from exc
    pid = db.new_id()
    pdir = project_dir(pid)
    name = (body.get("name") or "").strip()
    meta: dict = {}
    source_type = body.get("source_type") or ("youtube" if kind == "url" else "local")
    values: dict[str, Any] = {"source_type": source_type}
    if kind == "url":
        url = importer.validate_url(src.get("url", ""))
        meta = src.get("meta") or {}
        name = name or meta.get("title") or "Imported video"
        values.update(source_url=url)
    elif kind == "upload":
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",str(src.get("upload_id", ""))):
            raise HTTPException(422,"Invalid upload ID.")
        up = TMP_DIR / "uploads" / str(src.get("upload_id", ""))
        files = [f for f in up.glob("source.*") if not f.name.endswith(".part")] if up.is_dir() else []
        if not files:
            shutil.rmtree(pdir, ignore_errors=True)
            raise HTTPException(422, "Upload not found — please upload the file again.")
        orig = (up / "name.txt").read_text(encoding="utf-8") if (up / "name.txt").exists() else files[0].name
        dest = pdir / files[0].name
        shutil.move(str(files[0]), dest)
        shutil.rmtree(up, ignore_errors=True)
        name = name or Path(orig).stem
        meta = {"original_filename": orig}
        values.update(source_path=str(dest), media_path=str(dest))
    elif kind == "path":
        p = Path((src.get("path") or "").strip().strip('"'))
        if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
            shutil.rmtree(pdir, ignore_errors=True)
            raise HTTPException(422, "File not found")
        if src.get("copy"):
            dest = pdir / ("source" + p.suffix.lower())
            shutil.copy2(p, dest)
        else:
            dest = p.resolve()  # referenced in place — never deleted by the app
        name = name or p.stem
        meta = {"original_filename": p.name, "referenced": not src.get("copy")}
        values.update(source_path=str(dest), media_path=str(dest))
    else:
        shutil.rmtree(pdir, ignore_errors=True)
        raise HTTPException(422, "Unknown source type")
    rid = body.get("run_id")
    if rid:
        run = autopilot.get(rid)
        if not run or not run.get("config") or run["stopped"]:
            raise HTTPException(409, "This generation was stopped.")
        opts = quick.Options(**run["config"])
        try:
            quick.check_storage(opts, meta.get("duration") or 0)
        except (ValueError, OSError) as exc:
            raise HTTPException(422, str(exc)) from exc
        settings["quick"] = run["config"]
        meta.update(quick_run=rid, original_url=run["original"], video_id=run.get("video_id"))
        if kind == "url" and quick.youtube(url)[0] == run["source"]:
            meta["cached"] = quick.reuse(run["video_id"], pdir, values, opts)
    style = captions.normalize(body.get("caption_style") or {}, settings["gaming_mode"])
    db.insert("projects", {"id": pid, "name": name[:200], "status": "processing", "meta": meta, "settings": settings,
                           "caption_style": style, "analysis": {}, "created_at": db.now(), "updated_at": db.now(),
                           **values})
    if rid and not autopilot.attach(rid, pid):
        db.update("projects", pid, {"status": "cancelled"})
        raise HTTPException(409, "This generation was stopped.")
    queued = jobs.enqueue("process", f"Process “{name[:60]}”",
                 {"from_stage": "import", "skip_ai": bool(rid), "skip_previews": bool(body.get("skip_previews"))}, project_id=pid)
    if rid and (autopilot.get(rid) or {}).get("stopped"):
        jobs.cancel(queued["id"])
    return _with_counts(_public_project(db.get("projects", pid)))  # type: ignore[arg-type]


@app.get("/api/projects")
def list_projects():
    return [_with_counts(_public_project(p)) for p in db.query("projects", order="created_at DESC")]


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    raw = _project(pid)
    p = _with_counts(_public_project(raw))
    p["clips"] = [_public_clip(c, raw) for c in db.query("clips", "project_id=?", [pid], order="score DESC")]
    p["jobs"] = [_public_job(j) for j in db.query("jobs", "project_id=?", [pid], order="created_at DESC")[:20]]
    return p


@app.patch("/api/projects/{pid}")
def patch_project(pid: str, body: dict = Body(...)):
    p = _project(pid)
    upd: dict[str, Any] = {}
    if "name" in body and str(body["name"]).strip():
        upd["name"] = str(body["name"]).strip()[:200]
    if "settings" in body:
        upd["settings"] = _settings_from({**p["settings"], **body["settings"]})
    if "caption_style" in body:
        upd["caption_style"] = captions.normalize({**p["caption_style"], **body["caption_style"]},
                                                  p["settings"].get("gaming_mode"))
    upd["updated_at"] = db.now()
    db.update("projects", pid, upd)
    return get_project(pid)


def _active_jobs(pid: str) -> list[dict]:
    return db.query("jobs", "project_id=? AND status NOT IN ('completed','failed','cancelled')", [pid])


@app.delete("/api/projects/{pid}")
def delete_project(pid: str, delete_exports: bool = False):
    p = _project(pid)
    for run in autopilot.list_runs():
        if run.get("project_id") == pid:
            if run["status"] == "running":
                raise HTTPException(409, "Cancel processing first, then delete the project.")
            autopilot.remove(run["id"])
    for j in _active_jobs(pid):
        jobs.cancel(j["id"])
    deadline = time.time() + 10
    while _active_jobs(pid) and time.time() < deadline:
        time.sleep(0.3)
    if delete_exports:
        for e in db.query("exports", "project_id=?", [pid]):
            ep = Path(e["path"])
            ep.unlink(missing_ok=True)
            try:
                if ep.parent != EXPORTS_DIR and not any(ep.parent.iterdir()):
                    ep.parent.rmdir()
            except OSError:
                pass
    db.execute("DELETE FROM exports WHERE project_id=?", [pid])
    db.execute("DELETE FROM clips WHERE project_id=?", [pid])
    db.execute("DELETE FROM jobs WHERE project_id=?", [pid])
    db.delete("projects", pid)
    # Only the project's own folder is removed; referenced original files are untouched.
    shutil.rmtree(PROJECTS_DIR / pid, ignore_errors=True)
    return {"ok": True, "deleted": p["name"]}


@app.post("/api/projects/{pid}/duplicate")
def duplicate_project(pid: str):
    p = _project(pid)
    if _active_jobs(pid):
        raise HTTPException(409, "Wait for processing to finish before duplicating.")
    nid = db.new_id()
    src_dir, dst_dir = PROJECTS_DIR / pid, project_dir(nid)

    def link_or_copy(a: Path, b: Path):
        try:
            os.link(a, b)  # hard link: no extra disk space, survives deleting the original project
        except OSError:
            shutil.copy2(a, b)

    for f in src_dir.iterdir():
        if f.is_file():
            link_or_copy(f, dst_dir / f.name)

    def remap(path: str | None) -> str | None:
        if not path:
            return path
        pp = Path(path)
        return str(dst_dir / pp.name) if pp.parent == src_dir else path

    new = {**p, "id": nid, "name": f"{p['name']} (copy)", "created_at": db.now(), "updated_at": db.now(),
           "source_path": remap(p.get("source_path")), "media_path": remap(p.get("media_path")),
           "proxy_path": remap(p.get("proxy_path")), "thumbnail_path": remap(p.get("thumbnail_path"))}
    db.insert("projects", new)
    for c in db.query("clips", "project_id=?", [pid]):
        cid = db.new_id()
        cd = clip_dir(nid, cid)
        old_thumb = Path(c["thumbnail_path"]) if c.get("thumbnail_path") else None
        if old_thumb and old_thumb.exists():
            shutil.copy2(old_thumb, cd / "thumb.jpg")
        db.insert("clips", {**c, "id": cid, "project_id": nid, "created_at": db.now(), "updated_at": db.now(),
                            "thumbnail_path": str(cd / "thumb.jpg") if old_thumb else None})
    return _with_counts(_public_project(db.get("projects", nid)))  # type: ignore[arg-type]


@app.post("/api/projects/{pid}/reprocess")
def reprocess(pid: str, body: dict = Body(default={})):
    p = _project(pid)
    if _active_jobs(pid):
        raise HTTPException(409, "This project is already being processed.")
    mode = body.get("mode", "moments")
    if body.get("settings"):
        db.update("projects", pid, {"settings": _settings_from({**p["settings"], **body["settings"]})})
    pdir = PROJECTS_DIR / pid
    if mode == "full":
        for name in ("transcript.json", "transcript.chunks.jsonl", "audio.npz", "visual.npz", "faces.json"):
            (pdir / name).unlink(missing_ok=True)
    stage = "import" if mode == "full" else "moments"
    db.update("projects", pid, {"status": "processing", "updated_at": db.now()})
    label = "Re-analyze" if mode == "full" else ("Regenerate clips" if body.get("regenerate") else "Re-detect moments")
    j = jobs.enqueue("process", f"{label} “{p['name'][:50]}”",
                     {"from_stage": stage, "regenerate": bool(body.get("regenerate"))}, project_id=pid)
    return _public_job(j)


@app.get("/api/projects/{pid}/transcript")
def project_transcript(pid: str):
    _project(pid)
    t = PROJECTS_DIR / pid / "transcript.json"
    if not t.exists():
        _404("Transcript not available yet")
    tr = json.loads(t.read_text(encoding="utf-8"))
    return {"language": tr.get("language"), "segments": [{"start": s["start"], "end": s["end"], "text": s["text"]}
                                                         for s in tr["segments"]]}


@app.get("/api/projects/{pid}/waveform")
def waveform(pid: str, start: float, end: float, points: int = 600):
    _project(pid)
    f = PROJECTS_DIR / pid / "audio.npz"
    if not f.exists():
        return {"start": start, "end": end, "values": []}
    import numpy as np

    from .pipeline import audio_analysis
    a = audio_analysis.load(f)
    seg = audio_analysis.window(a["rms_db"], max(0.0, start), end)
    points = max(10, min(2000, points))
    if len(seg) == 0:
        return {"start": start, "end": end, "values": []}
    bins = np.array_split(seg, min(points, len(seg)))
    vals = np.array([b.max() for b in bins])
    lo, hi = max(a["floor_db"], -60.0), float(np.percentile(a["rms_db"], 99.5))
    norm = np.clip((vals - lo) / max(1.0, hi - lo), 0, 1)
    return {"start": start, "end": end, "values": [round(float(v), 3) for v in norm]}


@app.get("/api/projects/{pid}/media/{kind}")
def project_media(pid: str, kind: str):
    p = _project(pid)
    path = {"proxy": p.get("proxy_path") or p.get("media_path"), "source": p.get("media_path"),
            "thumb": p.get("thumbnail_path")}.get(kind)
    if not path or not Path(path).exists():
        _404("Media not available")
    mt = "image/jpeg" if kind == "thumb" else None
    return FileResponse(path, media_type=mt, headers={"Cache-Control": "no-cache"})


@app.post("/api/projects/{pid}/clips")
def create_manual_clip(pid: str, body: dict = Body(...)):
    p = _project(pid)
    start, end = float(body["start"]), float(body["end"])
    if end - start < 1 or start < 0 or end > (p["duration"] or 0) + 0.5:
        raise HTTPException(422, "Invalid clip range")
    cid = db.new_id()
    text = _text_between(pid, start, end)
    from .pipeline import social
    soc = social.generate(text, [], p["settings"].get("style", "general"), p["settings"].get("gaming_mode"), p["name"])
    cd = clip_dir(pid, cid)
    media.make_thumbnail(p["media_path"], cd / "thumb.jpg", start + min(2, (end - start) / 2), 360)
    rank = (db.scalar("SELECT COALESCE(MAX(rank),0) FROM clips WHERE project_id=?", [pid]) or 0) + 1
    db.insert("clips", {"id": cid, "project_id": pid, "rank": rank, "start": start, "end": end,
                        "title": body.get("title") or soc["title"], "reason": "Created manually.", "score": 0,
                        "scores": {}, "tags": ["manual"], "transcript": text, "social": soc, "edit": {},
                        "status": "selected", "origin": "manual", "thumbnail_path": str(cd / "thumb.jpg"),
                        "created_at": db.now(), "updated_at": db.now()})
    return _public_clip(db.get("clips", cid))  # type: ignore[arg-type]


# -------------------------------------------------------------------------------------- clips
_words_cache: dict[str, tuple[float, list[dict]]] = {}


def _project_words(pid: str) -> list[dict]:
    t = PROJECTS_DIR / pid / "transcript.json"
    if not t.exists():
        return []
    m = t.stat().st_mtime
    hit = _words_cache.get(pid)
    if hit and hit[0] == m:
        return hit[1]
    tr = json.loads(t.read_text(encoding="utf-8"))
    words = [w for s in tr.get("segments", []) for w in s.get("words", []) if w["w"].strip()]
    _words_cache[pid] = (m, words)
    return words


def _text_between(pid: str, start: float, end: float) -> str:
    return "".join(w["w"] for w in _project_words(pid) if w["s"] >= start - 0.05 and w["s"] < end).strip()


def _clip_words(c: dict) -> list[dict]:
    if c.get("words"):
        return [w for w in c["words"] if w["e"] > c["start"] and w["s"] < c["end"]]
    return [w for w in _project_words(c["project_id"]) if w["e"] > c["start"] and w["s"] < c["end"]]


@app.get("/api/clips")
def list_clips(status: str | None = None, project_id: str | None = None, exported: bool | None = None):
    where, params = [], []
    if status:
        where.append("status=?"); params.append(status)
    if project_id:
        where.append("project_id=?"); params.append(project_id)
    rows = db.query("clips", " AND ".join(where), params, order="updated_at DESC")
    projects = {p["id"]: p for p in db.query("projects")}
    names = {k: v["name"] for k, v in projects.items()}
    out = []
    for c in rows:
        pc = _public_clip(c, projects.get(c["project_id"]))
        if exported is True and not pc["exports"]:
            continue
        pc["project_name"] = names.get(c["project_id"], "")
        out.append(pc)
    return out


@app.get("/api/clips/{cid}")
def get_clip(cid: str):
    c = _clip(cid)
    p = _project(c["project_id"])
    out = _public_clip(c, p)
    words = _clip_words(c)
    out["words"] = words
    out["segments"] = captions.segments_from_words(words)
    out["edit_merged"] = render.merged_edit(c, p)
    out["caption_style_merged"] = render.caption_style(c, p)
    out["project"] = {k: p[k] for k in ("id", "name", "duration", "width", "height", "fps", "settings", "source_type")}
    out["project"]["facecam"] = (p["analysis"].get("faces") or {}).get("facecam")
    out["project"]["has_proxy"] = bool(p.get("proxy_path") and Path(p["proxy_path"]).exists())
    siblings = db.query("clips", "project_id=? AND status!='rejected'", [p["id"]], order="score DESC")
    out["siblings"] = [{"id": s["id"], "title": s["title"], "score": s["score"]} for s in siblings]
    return out


@app.patch("/api/clips/{cid}")
def patch_clip(cid: str, body: dict = Body(...)):
    c = _clip(cid)
    p = _project(c["project_id"])
    upd: dict[str, Any] = {}
    if "start" in body or "end" in body:
        start = float(body.get("start", c["start"]))
        end = float(body.get("end", c["end"]))
        dur = p["duration"] or end
        start, end = max(0.0, start), min(dur, end)
        if end - start < 1.0:
            raise HTTPException(422, "A clip must be at least 1 second long.")
        upd.update(start=round(start, 3), end=round(end, 3))
        if not c.get("words"):
            upd["transcript"] = _text_between(p["id"], start, end)
        else:
            upd["transcript"] = "".join(w["w"] for w in c["words"] if start - 0.05 <= w["s"] < end).strip()
        if abs(start - c["start"]) > 0.5:
            cd = clip_dir(p["id"], cid)
            media.make_thumbnail(p["media_path"], cd / "thumb.jpg", start + min(2, (end - start) / 2), 360)
    for key in ("title",):
        if key in body:
            upd[key] = str(body[key])[:300]
    if "status" in body:
        if body["status"] not in ("suggested", "selected", "rejected"):
            raise HTTPException(422, "Bad status")
        upd["status"] = body["status"]
    if "social" in body and isinstance(body["social"], dict):
        upd["social"] = {**(c.get("social") or {}), **body["social"], "edited": True}
    if "edit" in body and isinstance(body["edit"], dict):
        e = {**(c.get("edit") or {}), **body["edit"]}
        if e.get("caption_style"):
            e["caption_style"] = {k: v for k, v in e["caption_style"].items() if v is not None}
        upd["edit"] = e
    upd["updated_at"] = db.now()
    db.update("clips", cid, upd)
    return get_clip(cid)


@app.post("/api/clips/bulk")
def bulk_clips(body: dict = Body(...)):
    ids = body.get("ids") or []
    status = body.get("status")
    if status not in ("suggested", "selected", "rejected"):
        raise HTTPException(422, "Bad status")
    for i in ids:
        if db.get("clips", i):
            db.update("clips", i, {"status": status, "updated_at": db.now()})
    return {"ok": True, "count": len(ids)}


@app.delete("/api/clips/{cid}")
def delete_clip(cid: str):
    c = _clip(cid)
    db.delete("clips", cid)
    shutil.rmtree(PROJECTS_DIR / c["project_id"] / "clips" / cid, ignore_errors=True)
    return {"ok": True}


@app.put("/api/clips/{cid}/transcript")
def put_transcript(cid: str, body: dict = Body(...)):
    c = _clip(cid)
    segs = body.get("segments") or []
    base = _clip_words(c)
    words = captions.apply_text_edits(base, segs)
    text = "".join(w["w"] for w in words).strip()
    db.update("clips", cid, {"words": words, "transcript": text, "updated_at": db.now()})
    return get_clip(cid)


@app.delete("/api/clips/{cid}/transcript")
def reset_transcript(cid: str):
    c = _clip(cid)
    db.update("clips", cid, {"words": None, "transcript": _text_between(c["project_id"], c["start"], c["end"]),
                             "updated_at": db.now()})
    return get_clip(cid)


@app.post("/api/clips/{cid}/caption-layout")
def caption_layout(cid: str, body: dict = Body(default={})):
    c = _clip(cid)
    p = _project(c["project_id"])
    style = render.caption_style(c, p)
    if body.get("style"):
        style = captions.normalize({**style, **body["style"]}, p["settings"].get("gaming_mode"))
    start = float(body.get("start", c["start"]))
    end = float(body.get("end", c["end"]))
    aspect = body.get("aspect") or render.merged_edit(c, p).get("aspect", "9:16")
    W, H = reframe.output_size(aspect if aspect in reframe.ASPECTS else "9:16", 1080)
    fitted = captions.fit_to_frame(style, W, H)
    probe_clip = {**c, "start": start, "end": end}
    return {"style": style, "fitted": {"position_y": fitted["position_y"], "max_chars": fitted["max_chars"]},
            "safe_area": reframe.SAFE_AREAS[aspect if aspect in reframe.SAFE_AREAS else "9:16"],
            "pages": captions.layout(_clip_words(probe_clip), start, end, fitted)}


@app.post("/api/clips/{cid}/track")
def clip_track(cid: str, body: dict = Body(default={})):
    c = _clip(cid)
    p = _project(c["project_id"])
    edit = {**render.merged_edit(c, p), **(body.get("edit") or {})}
    aspect = reframe.ASPECTS.get(edit.get("aspect", "9:16"), 9 / 16)
    key = reframe.track_key(c["start"], c["end"], edit)
    tpath = clip_dir(p["id"], cid) / f"track_{key}.json"
    if tpath.exists():
        return json.loads(tpath.read_text())
    info = {"width": p["width"], "height": p["height"], "duration": p["duration"]}
    exclude = edit.get("facecam") if p["settings"].get("gaming_mode") else None
    tr = reframe.compute_track(Path(p["media_path"]), info, c["start"], c["end"], aspect, exclude)
    tpath.write_text(json.dumps(tr))
    return tr


def _target_path(p: dict, c: dict, opts: dict) -> Path:
    folder = EXPORTS_DIR / render.slug(p["name"], 40)
    name = render.slug(opts.get("filename") or c.get("title") or f"clip-{c['rank']}")
    if opts.get("platform") and not opts.get("filename"):
        name = f"{name}-{render.PLATFORMS[opts['platform']]['suffix']}"
    return folder / f"{name}.mp4"


@app.post("/api/clips/{cid}/preview")
def clip_preview(cid: str):
    c = _clip(cid)
    j = jobs.enqueue("render", f"Preview “{c['title'][:50]}”", {"preview": True, "options": {}},
                     project_id=c["project_id"], clip_id=cid)
    return _public_job(j)


@app.post("/api/projects/{pid}/previews")
def project_previews(pid: str, body: dict = Body(default={})):
    """Render vertical previews for every clip whose preview is missing or out of date."""
    _project(pid)
    active = db.query("jobs", "project_id=? AND kind='previews' AND status NOT IN ('completed','failed','cancelled')", [pid])
    if active:
        return _public_job(active[0])
    ids = body.get("clip_ids") or [c["id"] for c in db.query("clips", "project_id=? AND status!='rejected'", [pid],
                                                             order="score DESC")]
    j = jobs.enqueue("previews", f"Vertical previews ({len(ids)} clips)", {"clip_ids": ids}, project_id=pid)
    return _public_job(j)


@app.get("/api/clips/{cid}/media/{kind}")
def clip_media(cid: str, kind: str):
    c = _clip(cid)
    if kind == "thumb":
        path = c.get("thumbnail_path")
    elif kind == "preview":
        path = str(PROJECTS_DIR / c["project_id"] / "clips" / cid / "preview.mp4")
    else:
        path = None
    if not path or not Path(path).exists():
        _404("Media not available")
    return FileResponse(path, headers={"Cache-Control": "no-cache"})


def _export_opts(o: dict) -> dict:
    s = settings_store.load()["export"]
    platform = o.get("platform") if o.get("platform") in render.PLATFORMS else None
    out = {"resolution": str(o.get("resolution", s["resolution"])),
           "aspect": render.PLATFORMS[platform]["aspect"] if platform else (o.get("aspect") or None),
           "platform": platform,
           "burn_subtitles": bool(o.get("burn_subtitles", True)),
           "normalize_audio": bool(o.get("normalize_audio", s["normalize_audio"])),
           "quality": o.get("quality", s["quality"]), "bitrate": o.get("bitrate") or None,
           "encoder": o.get("encoder", s["encoder"]), "watermark": o.get("watermark") or None,
           "filename": o.get("filename") or None, "overwrite": bool(o.get("overwrite", False))}
    if out["resolution"] not in ("1080", "720", "480"):
        out["resolution"] = "1080"
    if out["aspect"] not in (None, "9:16", "1:1", "16:9"):
        out["aspect"] = None
    return out


@app.post("/api/clips/{cid}/export")
def export_clip(cid: str, body: dict = Body(default={})):
    c = _clip(cid)
    p = _project(c["project_id"])
    opts = _export_opts(body.get("options") or {})
    target = _target_path(p, c, opts)
    if target.exists() and not opts["overwrite"] and not body.get("keep_both"):
        return JSONResponse({"conflict": True, "filename": target.name, "folder": str(target.parent)}, status_code=409)
    rid = body.get("run_id")
    if rid and ((autopilot.get(rid) or {}).get("project_id") != p["id"] or autopilot.get(rid)["stopped"]):
        raise HTTPException(409, "Generation stopped.")
    j = jobs.enqueue("render", f"Export “{c['title'][:50]}”", {"options": opts, "run_id": rid}, project_id=p["id"], clip_id=cid)
    if rid and (autopilot.get(rid) or {}).get("stopped"):
        jobs.cancel(j["id"])
    return _public_job(j)


@app.post("/api/export/batch")
def export_batch(body: dict = Body(...)):
    ids = body.get("clip_ids") or []
    opts = _export_opts(body.get("options") or {})
    opts["overwrite"] = False  # batch exports never overwrite; duplicates get " (2)" suffixes
    out = []
    for cid in ids:
        c = db.get("clips", cid)
        if not c:
            continue
        out.append(_public_job(jobs.enqueue("render", f"Export “{c['title'][:50]}”", {"options": opts},
                                            project_id=c["project_id"], clip_id=cid)))
    return out


# ------------------------------------------------------------------------------------ exports
@app.get("/api/exports")
def list_exports(project_id: str | None = None, clip_id: str | None = None):
    where, params = [], []
    if project_id:
        where.append("project_id=?"); params.append(project_id)
    if clip_id:
        where.append("clip_id=?"); params.append(clip_id)
    rows = db.query("exports", " AND ".join(where), params, order="created_at DESC")
    names = {p["id"]: p["name"] for p in db.query("projects")}
    clips = {c["id"]: c for c in db.query("clips")}
    out = []
    for e in rows:
        pe = _public_export(e)
        pe["project_name"] = names.get(e["project_id"], "(deleted project)")
        cl = clips.get(e["clip_id"])
        pe["clip_title"] = cl["title"] if cl else Path(e["path"]).stem
        pe["clip_exists"] = cl is not None
        out.append(pe)
    return out


@app.get("/api/exports/{eid}/file")
def export_file(eid: str, download: bool = False):
    e = db.get("exports", eid)
    if not e or not Path(e["path"]).exists():
        _404("File not found")
    p = Path(e["path"])
    return FileResponse(p, media_type="video/mp4", filename=p.name if download else None,
                        content_disposition_type="attachment" if download else "inline")


@app.delete("/api/exports/{eid}")
def delete_export(eid: str, delete_file: bool = False):
    e = db.get("exports", eid)
    if not e:
        _404()
    if delete_file:
        Path(e["path"]).unlink(missing_ok=True)
    db.delete("exports", eid)
    return {"ok": True}


@app.post("/api/exports/{eid}/reveal")
def reveal_export(eid: str):
    e = db.get("exports", eid)
    if not e or not Path(e["path"]).exists():
        _404("File not found")
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(Path(e["path"]))])
    return {"ok": True}


@app.post("/api/exports/zip")
def export_zip(body: dict = Body(...)):
    ids = body.get("export_ids") or []
    if body.get("clip_ids"):
        for cid in body["clip_ids"]:
            ex = db.query("exports", "clip_id=?", [cid], order="created_at DESC")
            ex = [x for x in ex if Path(x["path"]).exists()]
            if ex:
                ids.append(ex[0]["id"])
    if not ids:
        raise HTTPException(422, "No exported files to pack. Export the clips first.")
    j = jobs.enqueue("zip", f"ZIP “{(body.get('name') or 'clips')[:50]}”", {"export_ids": ids,
                                                                            "name": body.get("name") or "clips"})
    return _public_job(j)


@app.get("/api/jobs/{jid}/file")
def job_file(jid: str):
    j = db.get("jobs", jid)
    if not j or j["status"] != "completed" or not j["result"].get("path") or not Path(j["result"]["path"]).exists():
        _404("File not available")
    p = Path(j["result"]["path"])
    return FileResponse(p, filename=p.name, content_disposition_type="attachment")


# ---------------------------------------------------------------------------------- autopilot
@app.post("/api/quick/inspect")
def inspect_quick(body: dict = Body(...)):
    try:
        return quick.inspect(str(body.get("source") or ""))
    except (ValueError, importer.ImportRefused) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/quick")
def start_quick(body: dict = Body(...)):
    original = str(body.get("source") or "").strip()
    try:
        try:
            opts = quick.Options.model_validate(body.get("config", {}))
        except ValueError as exc:
            detail = getattr(exc, "errors", lambda: [])()
            message = detail[0]["msg"].removeprefix("Value error, ") if detail else str(exc)
            raise HTTPException(422, message) from exc
        if opts.intelligence=="cloud" and not settings_store.load()["ai"].get("openai_api_key"):
            raise HTTPException(422,"Add an OpenAI key in Settings or choose Local AI in Advanced Settings.")
        src, vid = quick.youtube(original)
        if not body.get("again"):
            for run in autopilot.list_runs():
                if run.get("video_id") == vid and run["status"] == "completed" and run["clip_count"]:
                    return {**run, "existing": True}
        if not opts.output:
            opts.output=studio.preferences()["output"]
        quick.check_storage(opts)
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return autopilot.start(src, config=opts.model_dump(), original=original)


@app.post("/api/autopilot/{rid}/retry")
def retry_run(rid: str):
    run = autopilot.get(rid)
    if not run:
        _404("Run not found")
    if autopilot.describe(run)["status"] not in ("failed", "stopped"):
        raise HTTPException(409, "Only stopped or failed jobs can be retried.")
    pid = run.get("project_id") or ""
    if pid and not db.get("projects", pid):
        pid = ""
    if pid and _active_jobs(pid):
        raise HTTPException(409, "The previous job is still stopping. Retry in a few seconds.")
    if pid:
        for previous in autopilot.list_runs():
            if previous["project_id"] == pid and previous["status"] == "completed":
                if previous["clip_count"]:
                    return previous  # A retry already delivered this project. Generate Again is explicit.
                pid = ""  # Keep the edited project independent if all its exports are gone.
                break
    return autopilot.start(run["source"], run.get("options"), config=run.get("config"),
                           resume=pid, original=run.get("original", ""))


@app.delete("/api/autopilot/{rid}/clips/{filename}")
def remove_result(rid: str, filename: str):
    if not autopilot.forget_clip(rid, filename):
        raise HTTPException(409, "Clip unavailable or still processing.")
    return {"ok": True}


@app.post("/api/autopilot")
def autopilot_start(body: dict = Body(...)):
    """Paste a link or a file path: download/record, find moments, export, QC and organize - all automatic."""
    src = (body.get("source") or "").strip().strip('"')
    if not src:
        raise HTTPException(422, "Paste a YouTube / VOD link or the path of a video file.")
    if not re.match(r"^https?://", src, re.I):
        p = Path(src)
        if not p.is_file():
            raise HTTPException(422, "That is not a link, and no video file exists at that path.")
        if p.suffix.lower() not in VIDEO_EXTS:
            raise HTTPException(422, f"Unsupported file type {p.suffix}.")
    else:
        try:
            importer.validate_url(src)
        except importer.ImportRefused as e:
            raise HTTPException(422, str(e)) from e
    return autopilot.start(src, body.get("options") or {})


@app.get("/api/autopilot")
def autopilot_list(clips: bool = False):
    return autopilot.list_runs(clips)


@app.get("/api/autopilot/{rid}")
def autopilot_get(rid: str):
    r = autopilot.get(rid)
    if not r:
        _404("Run not found")
    return autopilot.describe(r, with_clips=True)


@app.get("/api/autopilot/{rid}/archive")
def autopilot_archive(rid: str, files: str = "", metadata: bool=False):
    run = autopilot_get(rid)
    if run["status"] != "completed" or not run["clips"]:
        raise HTTPException(409, "Wait for the clips to finish.")
    if files:
        selected = set(files.split(","))
        run["clips"] = [c for c in run["clips"] if c["file"] in selected]
        if len(run["clips"]) != len(selected):
            _404("A selected clip is missing. Refresh the results and try again.")
    with tempfile.NamedTemporaryFile(dir=TMP_DIR, suffix=".zip", delete=False) as f:
        archive = Path(f.name)
    try:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as z:
            for item in run["clips"]:
                path = autopilot.file_path(rid, item["file"])
                if not path or path.suffix.lower() != ".mp4":
                    _404("Clip missing. Check the output folder.")
                z.write(path, path.name)
                if metadata:
                    post="\n\n".join(str(x) for x in (item["title"],item.get("alternative"),item.get("hook"),
                        item.get("description")," ".join(item.get("hashtags") or []),item.get("reason")) if x)
                    z.writestr(path.stem+".txt",post.encode("utf8"))
        return FileResponse(archive, filename=f"Clips-{rid}.zip", media_type="application/zip",
                            background=BackgroundTask(archive.unlink, missing_ok=True))
    except Exception:
        archive.unlink(missing_ok=True)
        raise


@app.post("/api/autopilot/{rid}/stop")
def autopilot_stop(rid: str):
    r = autopilot.stop(rid)
    if not r:
        _404("Run not found")
    return r


@app.delete("/api/autopilot/{rid}")
def autopilot_delete(rid: str):
    if not autopilot.remove(rid):
        raise HTTPException(409, "Stop the run first (finished files are never deleted from here).")
    return {"ok": True}


@app.post("/api/autopilot/{rid}/reveal")
def autopilot_reveal(rid: str, file: str | None = None):
    r = autopilot.get(rid)
    d = autopilot.describe(r) if r else None
    if not d or not d.get("folder") or not Path(d["folder"]).is_dir():
        _404("Output folder not available yet")
    target = autopilot.file_path(rid, file) if file else None
    if os.name == "nt":
        if target:
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            subprocess.Popen(["explorer", str(Path(d["folder"]))])
    return {"ok": True}


@app.get("/api/autopilot/{rid}/file")
def autopilot_file(rid: str, path: str, download: bool = False):
    p = autopilot.file_path(rid, path)
    if not p:
        _404("File not found")
    return FileResponse(p, filename=p.name if download else None,
                        content_disposition_type="attachment" if download else "inline",
                        headers={"Cache-Control": "no-cache"})


# --------------------------------------------------------------------------------------- jobs
@app.get("/api/jobs")
def list_jobs(active: bool = False, limit: int = 200):
    where = "status NOT IN ('completed','failed','cancelled')" if active else ""
    rows = db.query("jobs", where, order="created_at DESC")[:limit]
    return [_public_job(j) for j in rows]


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    j = db.get("jobs", jid)
    if not j:
        _404()
    return _public_job(j, with_log=True)  # type: ignore[arg-type]


@app.post("/api/jobs/{jid}/cancel")
def cancel_job(jid: str):
    j = jobs.cancel(jid)
    if not j:
        _404()
    return _public_job(j)  # type: ignore[arg-type]


@app.post("/api/jobs/{jid}/retry")
def retry_job(jid: str):
    j = jobs.retry(jid)
    if not j:
        _404()
    return _public_job(j)


@app.delete("/api/jobs")
def clear_jobs():
    db.execute("DELETE FROM jobs WHERE status IN ('completed','failed','cancelled')")
    return {"ok": True}


@app.delete("/api/jobs/{jid}")
def delete_job(jid: str):
    j = db.get("jobs", jid)
    if j and j["status"] in jobs.FINAL:
        db.delete("jobs", jid)
    return {"ok": True}
