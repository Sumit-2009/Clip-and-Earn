"""Job handlers: full project processing, clip rendering and ZIP export."""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path

import numpy as np

from .. import db, settings_store
from ..config import EXPORTS_DIR, clip_dir, project_dir
from ..quick import cache_key
from ..jobs import Cancelled, JobContext, enqueue, handler, on_end
from . import audio_analysis, importer, llm, media, moments, rank, render, social, transcribe, visual_analysis

# Overall progress budget per stage (start, end)
P = {"import": (0.0, 0.12), "audio": (0.12, 0.2), "transcribe": (0.2, 0.75), "analyze": (0.75, 0.84),
     "moments": (0.84, 0.9), "clips": (0.9, 1.0)}


def _span(ctx: JobContext, stage: str):
    a, b = P[stage]
    return lambda f: ctx.progress(a + (b - a) * max(0.0, min(1.0, f)))


def _set_project(pid: str, **values) -> None:
    values["updated_at"] = db.now()
    db.update("projects", pid, values)


def _save_cache(path: Path, value: dict, writer=None):
    # Readers should only ever see a finished analysis cache, even after an interruption.
    part = path.with_suffix(f".{uuid.uuid4().hex}.part{path.suffix}")
    try:
        if writer:
            writer(part, value)
        else:
            part.write_text(json.dumps(value), encoding="utf-8")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def _cached_json(path: Path, required: str, kind: type | tuple[type, ...]):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get(required), kind):
            return data
    except (OSError, ValueError):
        pass
    return None


@on_end
def _project_status_on_end(job: dict, status: str, error: str | None) -> None:
    if job["kind"] == "process" and job.get("project_id"):
        p = db.get("projects", job["project_id"])
        if p and p["status"] == "processing":
            has_clips = db.scalar("SELECT COUNT(*) FROM clips WHERE project_id=?", [p["id"]])
            _set_project(p["id"], status="ready" if has_clips and status == "cancelled" else status)


# --------------------------------------------------------------------------------------
@handler("process")
def process_project(ctx: JobContext, job: dict) -> dict:
    pid = job["project_id"]
    payload = job["payload"]
    project = db.get("projects", pid)
    if not project:
        raise RuntimeError("Project no longer exists")
    pdir = project_dir(pid)
    quick = project["settings"].get("quick") or {}
    from_stage = payload.get("from_stage", "import")
    if quick and project.get("meta",{}).get("cached") and (pdir/"audio.npz").is_file():
        from_stage="resume"
        ctx.log("Reusing audio analysis" + (" and compatible word timestamps" if (pdir/"transcript.json").exists() else ""))
    profile=quick.get("profile","balanced")
    if quick and job.get("attempts", 0) > 1:
        from_stage = "resume"
    _set_project(pid, status="processing")
    timings: dict[str, float] = {}
    t_all = time.time()

    # ---------------- 1. import ----------------
    t0 = time.time()
    ctx.stage("importing", "Preparing source video")
    src_path = Path(project["media_path"]) if project.get("media_path") else None
    if not src_path or not src_path.exists():
        if project["source_type"] in ("youtube", "livestream") and project.get("source_url") and not project.get("source_path"):
            ctx.op("Downloading video")
            src_path, dl_meta = importer.download(ctx, project["source_url"], pdir, _span(ctx, "import"),
                                                  int(project["settings"].get("max_height", 1080)))
            upd = {"source_path": str(src_path), "meta": {**(project.get("meta") or {}), **dl_meta}}
            if project["name"] in ("", "Imported video") and dl_meta.get("title"):
                upd["name"] = dl_meta["title"][:200]
            _set_project(pid, **upd)
            project = db.get("projects", pid)
        elif project.get("source_path") and Path(project["source_path"]).exists():
            src_path = Path(project["source_path"])
        else:
            raise RuntimeError("The source video file is missing. It may have been moved or deleted.")
    ctx.op("Reading video information")
    info = media.probe(src_path)
    if quick and not info["has_audio"]:
        raise RuntimeError("This video has no audio track. Choose a video with sound.")
    if not info["has_audio"]:
        ctx.log("Warning: the video has no audio track — transcription will be empty.")
    if not info["has_video"]:
        raise RuntimeError("This file has no video stream.")
    thumb = pdir / "thumb.jpg"
    if not thumb.exists():
        media.make_thumbnail(src_path, thumb, min(info["duration"] * 0.1, 30), 640)
    meta = dict(project.get("meta") or {})
    meta.update({k: info[k] for k in ("vcodec", "acodec", "format", "bit_rate", "has_audio")})
    _set_project(pid, media_path=str(src_path), duration=info["duration"], width=info["width"],
                 height=info["height"], fps=info["fps"], file_size=info["size"], thumbnail_path=str(thumb), meta=meta)
    ctx.log(f"Source: {info['width']}×{info['height']} {info['vcodec']} · {info['duration'] / 60:.1f} min · "
            f"{info['size'] / 1e9:.2f} GB")
    ctx.progress(P["import"][1])
    timings["import"] = time.time() - t0
    duration = info["duration"]

    # ---------------- 2. audio ----------------
    t0 = time.time()
    wav, anpz = pdir / "audio.wav", pdir / "audio.npz"
    a = None
    if from_stage != "import" and anpz.exists():
        try:
            a = audio_analysis.load(anpz)
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
            ctx.log("Incomplete audio analysis. Rebuilding from the local source.")
    if a is None:
        ctx.stage("extracting_audio", "Extracting audio track (16 kHz mono)")
        if not wav.exists() and info["has_audio"]:
            media.extract_audio(src_path, wav, ctx, duration, lambda f: _span(ctx, "audio")(0.7 * f))
        if info["has_audio"]:
            ctx.op("Measuring loudness, silence and energy peaks")
            a = audio_analysis.analyze(wav, lambda f: _span(ctx, "audio")(0.7 + 0.3 * f), ctx.check)
        else:
            n = int(duration / audio_analysis.HOP) + 1
            a = {"rms_db": np.full(n, -90, np.float32), "peak": np.zeros(n, np.float32),
                 "silent": np.ones(n, bool), "excite": np.zeros(n, np.float32), "floor_db": -90.0,
                 "silence_db": -80.0}
        _save_cache(anpz, a, audio_analysis.save)
    sil = audio_analysis.silences(a)
    ctx.log(f"Audio: noise floor {a['floor_db']:.0f} dB, {len(sil)} silent gaps, "
            f"{float(np.mean(a['silent'])):.0%} silence")
    timings["audio"] = time.time() - t0

    # ---------------- 3. visual analysis (background) + proxy ----------------
    vnpz, fjson = pdir / "visual.npz", pdir / "faces.json"
    bg: dict = {"progress": 0.0, "label": "", "error": None}
    proxy = pdir / "proxy.mp4"
    needs_proxy = not media.browser_playable(info, src_path)
    survey = _cached_json(fjson, "face_ratio", (float, int))
    visual = None
    if vnpz.exists():
        try:
            visual = visual_analysis.load(vnpz)
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
            ctx.log("Incomplete scene analysis. Rebuilding from the local source.")

    info["analysis_fps"]={"fast":1,"balanced":2,"quality":4}[profile]
    samples=min({"fast":40,"balanced":140,"quality":240}[profile],max(24,int(duration/{"fast":9,"balanced":5,"quality":3}[profile])))
    def background():
        nonlocal visual, survey
        started=time.monotonic()
        try:
            if visual is None:
                bg["label"] = "scene & motion analysis"
                v = visual_analysis.scene_motion(src_path, {**info, "keyframes_only": bool(project["settings"].get("fast_visual"))}, ctx, lambda f: bg.__setitem__("progress", 0.6 * f))
                _save_cache(vnpz, v, visual_analysis.save)
                visual = v
            if survey is None:
                bg["label"] = "face & facecam survey"
                fs = visual_analysis.face_survey(src_path, info, ctx, samples if quick else 36,
                                                 lambda f: bg.__setitem__("progress", 0.6 + 0.15 * f))
                _save_cache(fjson, fs)
                survey = fs
            if needs_proxy and not proxy.exists():
                bg["label"] = "browser preview encode"
                media.make_proxy(src_path, proxy, ctx, duration, lambda f: bg.__setitem__("progress", 0.75 + 0.25 * f),
                                 cpu_only=quick.get("device") == "cpu")
            timings["visual_parallel"]=time.monotonic()-started
            bg["progress"] = 1.0
        except Cancelled:
            bg["error"] = "cancelled"
        except Exception as e:  # noqa: BLE001
            bg["error"] = str(e)

    bg_thread = threading.Thread(target=background, daemon=True, name=f"visual-{pid}")
    if from_stage == "import" or visual is None or survey is None or (needs_proxy and not proxy.exists()):
        bg_thread.start()

    # ---------------- 4. transcription ----------------
    t0 = time.time()
    tjson = pdir / "transcript.json"
    language = project["settings"].get("language", "auto")
    tr = _cached_json(tjson, "segments", list) if from_stage != "import" else None
    cached_transcript = tr is not None
    if not cached_transcript:
        ctx.stage("transcribing", "Loading speech recognition model")
        if info["has_audio"]:
            if not wav.exists():
                media.extract_audio(src_path, wav, ctx, duration)
            tr = transcribe.transcribe(ctx, wav, pdir, language, a["rms_db"], audio_analysis.HOP,
                                       _span(ctx, "transcribe"), **({"device": quick["device"],"profile":profile} if quick else {}))
        else:
            tr = {"language": language if language != "auto" else "en", "duration": duration, "segments": []}
        _save_cache(tjson, tr)
    nwords = sum(len(s.get("words", [])) for s in tr["segments"])
    ctx.log(f"Transcript: {len(tr['segments'])} segments, {nwords} words, language={tr.get('language')}, "
            f"model={tr.get('model')} on {tr.get('device')}/{tr.get('compute_type')}")
    ctx.progress(P["transcribe"][1])
    timings["transcribe"] = time.time() - t0

    # ---------------- 5. wait for visual ----------------
    t0 = time.time()
    ctx.stage("analyzing", "Analyzing scenes, motion and faces")
    while bg_thread.is_alive():
        ctx.check()
        _span(ctx, "analyze")(bg["progress"])
        ctx.op(f"Analyzing video: {bg['label']} ({bg['progress']:.0%})")
        bg_thread.join(timeout=0.5)
    if bg["error"] == "cancelled":
        raise Cancelled()
    if bg["error"]:
        ctx.log(f"Visual analysis problem (continuing with audio/text only): {bg['error']}")
    fsurvey = survey or {}
    if needs_proxy and proxy.exists():
        _set_project(pid, proxy_path=str(proxy))
    elif not needs_proxy:
        _set_project(pid, proxy_path=str(src_path))
    if visual is not None:
        ctx.log(f"Visual: {len(visual['cuts'])} scene cuts; faces in {fsurvey.get('face_ratio', 0):.0%} of samples"
                + (f"; facecam detected at {fsurvey['facecam']}" if fsurvey.get("facecam") else ""))
    ctx.progress(P["analyze"][1])
    timings["analyze"] = time.time() - t0

    # ---------------- 6. moments ----------------
    t0 = time.time()
    ctx.stage("finding_moments", "Scoring candidate moments")
    project = db.get("projects", pid)
    prefs = project["settings"]
    existing = db.query("clips", "project_id=?", [pid])
    regenerate = payload.get("regenerate", False)
    keep = [c for c in existing if c["status"] in ("selected", "rejected") or c["origin"] == "manual"
            or (c.get("edit") or {}) or c.get("words")]
    drop = [c for c in existing if c not in keep]
    exclude = [(c["start"], c["end"]) for c in keep]
    avoid = [(c["start"], c["end"]) for c in drop] if regenerate else []
    count = moments.target_count(prefs, duration)
    count_new = max(1, count - len([c for c in keep if c["status"] != "rejected"])) if not regenerate else count
    if quick:
        ctx.op("Local heuristics · analysing speech, motion and audio across the timeline")
        eng,cands,_=rank.run(ctx,tr,a,visual,fsurvey,prefs,duration,project["name"])
        prefs.update(style=eng.style,gaming_mode=eng.gaming)
        _set_project(pid,settings=prefs)
    else:
        eng, cands, _ = moments.run(tr, a, visual, fsurvey, prefs, duration, count=0)
    ctx.log(f"{len(cands)} candidate windows scored ({len(eng.sents)} sentences, {len(eng.peaks())} energy peaks)")
    ctx.progress(P["moments"][0] + 0.02)
    use_ai = not quick and llm.enabled() and bool(eng.words) and not payload.get("skip_ai")
    pool_n = min(int(settings_store.load()["ai"]["max_candidates"]), max(count_new * 3, 12)) if use_ai else count_new
    if quick:
        picked,ai_info=rank.choose(ctx,eng,cands,count_new,exclude,avoid,pdir,quick,
            lambda f:_span(ctx,"moments")(.38+.6*f))
        ctx.log(f"Profile {eng.style} · {ai_info['provider']} · {ai_info['reviewed']} AI reviews")
        if not picked:
            raise RuntimeError("No strong moments found. Try a wider duration range or a longer video with clear audio.")
    else:
        picked=eng.select(cands,pool_n,exclude,avoid)
        ai_info = {"used": False, **llm.describe()}
    reviews: dict[str, dict] = {}
    if use_ai and picked:
        ctx.op(f"AI review with {ai_info['provider']} ({ai_info['model']}) — sending {len(picked)} transcripts")
        items = []
        for k, c in enumerate(picked):
            sig = ", ".join(c.tags) or "none"
            if c.raw.get("hot", 0) > 0.1:
                sig += f", loud {c.raw['hot']:.0%}"
            items.append({"id": f"c{k}", "duration": c.end - c.start, "signals": sig,
                          "text": eng.text(c.start, c.end)[:2500]})
        try:
            reviews = llm.review(items, {"name": project["name"], "style": prefs.get("style"),
                                         "gaming": prefs.get("gaming_mode"),
                                         "preferred": prefs.get("preferred_moments")}, ctx.log,
                                 lambda b, n: _span(ctx, "moments")(0.2 + 0.8 * b / n))
            ai_info["used"] = bool(reviews)
        except Exception as e:  # noqa: BLE001 - AI is optional, fall back to the local engine
            ai_info["error"] = str(e)
            ctx.log(f"AI review failed, using local analysis only: {e}")
        for k, c in enumerate(picked):
            r = reviews.get(f"c{k}")
            if not r:
                continue
            local = c.score
            c.score = round(0.55 * float(r.get("overall", local)) + 0.45 * local, 1)
            if not r.get("keep", True):
                c.score = round(c.score * 0.6, 1)
            for d in ("hook", "context", "emotion", "info", "story", "engagement", "ending", "standalone"):
                if isinstance(r.get(d), (int, float)):
                    c.dims[d] = round(0.6 * float(r[d]) + 0.4 * c.dims[d], 1)
            c.raw["ai"] = r
        picked.sort(key=lambda c: c.score, reverse=True)
        picked = picked[:count_new]
    ctx.progress(P["moments"][1])
    timings["moments"] = time.time() - t0

    # ---------------- 7. clips ----------------
    t0 = time.time()
    ctx.stage("generating_clips", f"Creating {len(picked)} clips")
    for c in drop:
        db.delete("clips", c["id"])
        shutil.rmtree(project_dir(pid) / "clips" / c["id"], ignore_errors=True)
    start_rank = max([c["rank"] for c in keep], default=0)
    used_titles = {c["title"] for c in keep}
    for k, c in enumerate(sorted(picked, key=lambda x: -x.score)):
        ctx.check()
        cid = db.new_id()
        text = eng.text(c.start, c.end)
        meta_local = social.generate(text, c.tags, eng.style, eng.gaming, project["name"], eng.idf, used_titles)
        used_titles.add(meta_local["title"])
        r = c.raw.get("ai")
        if r:
            soc = {"title": r.get("title") or meta_local["title"], "hook": r.get("hook_line") or meta_local["hook"],
                   "shorts_title": r.get("shorts_title") or meta_local["shorts_title"],
                   "description": r.get("description") or meta_local["description"],
                   "hashtags": r.get("hashtags") or meta_local["hashtags"],
                   "caption": r.get("caption") or meta_local["caption"], "source": ai_info["provider"]}
            reason = f"{r.get('reason', '').strip()} (Local signals: {eng.reason(c)})"
            tags = list(dict.fromkeys([*c.tags, *[t.lower() for t in r.get("categories", [])]]))
        else:
            soc, reason, tags = meta_local, eng.reason(c), c.tags
        if quick:
            soc,reason=rank.metadata(eng,c,quick,project["name"])
            text=" ".join(s.text for s in eng.sents[c.i:c.j+1])
        thumb_t = c.peak if c.peak and c.start < c.peak < c.end else (c.start + min(3.0, (c.end - c.start) / 2))
        cdir = clip_dir(pid, cid)
        tpath = cdir / "thumb.jpg"
        media.make_thumbnail(src_path, tpath, thumb_t, 360)
        db.insert("clips", {
            "id": cid, "project_id": pid, "rank": start_rank + k + 1, "start": round(c.start, 3),
            "end": round(c.end, 3), "title": soc["title"], "reason": reason, "score": c.score,
            "scores": {**c.dims, "origin": c.origin}, "tags": tags, "transcript": text, "words": None,
            "social": soc, "edit": {}, "status": "suggested", "origin": "auto",
            "thumbnail_path": str(tpath) if tpath.exists() else None, "created_at": db.now(), "updated_at": db.now()})
        _span(ctx, "clips")(0.9 * (k + 1) / max(1, len(picked)))
    timings["clips"] = time.time() - t0
    analysis = {
        "cache_key":cache_key(src_path) if quick else "",
        "asr_options":settings_store.load()["transcription"],"transcript_cached":cached_transcript,
        "language": tr.get("language"), "whisper_model": tr.get("model"), "whisper_device": tr.get("device"),
        "compute_type": tr.get("compute_type"), "segments": len(tr["segments"]), "words": nwords,
        "sentences": len(eng.sents), "candidates": len(cands), "energy_peaks": len(eng.peaks()),
        "scene_cuts": int(len(visual["cuts"])) if visual is not None else None,
        "silence_ratio": round(float(np.mean(a["silent"])), 3), "faces": fsurvey, "ai": ai_info,
        "style": eng.style, "gaming": eng.gaming, "timings": {k: round(v, 1) for k, v in timings.items()},
        "total_seconds": round(time.time() - t_all, 1), "processed_at": db.now(),
        "keywords": social.keywords(" ".join(s["text"] for s in tr["segments"][:4000]), 12, eng.idf),
    }
    _set_project(pid, status="ready", analysis=analysis)
    ctx.log(f"Done: {len(picked)} clips in {analysis['total_seconds']:.0f}s")
    # Render the vertical (final-composition) previews in the background preview lane.
    new_ids = [c["id"] for c in db.query("clips", "project_id=? AND status!='rejected'", [pid], order="score DESC")]
    if new_ids and not payload.get("skip_previews"):  # autopilot exports straight away instead
        enqueue("previews", f"Vertical previews ({len(new_ids)} clips)", {"clip_ids": new_ids}, project_id=pid)
    return {"clips": len(picked)}


# --------------------------------------------------------------------------------------
@handler("render")
def render_job(ctx: JobContext, job: dict) -> dict:
    p = job["payload"]
    clip = db.get("clips", job["clip_id"])
    if not clip:
        raise RuntimeError("Clip no longer exists")
    project = db.get("projects", clip["project_id"])
    if not project or not project.get("media_path") or not Path(project["media_path"]).exists():
        raise RuntimeError("The project's source video is missing.")
    ctx.stage("rendering", "Preparing render")
    res = render.render_clip(ctx, project, clip, p.get("options", {}), preview=bool(p.get("preview")))
    ctx.log(f"Wrote {res['path']} ({res['size'] / 1e6:.1f} MB)")
    return res


@handler("previews")
def previews_job(ctx: JobContext, job: dict) -> dict:
    """Fast 540p renders of the final vertical composition for every clip (skips fresh ones)."""
    ids = job["payload"].get("clip_ids") or []
    ctx.stage("rendering", f"Rendering vertical previews for {len(ids)} clips")
    done = skipped = 0
    for i, cid in enumerate(ids):
        ctx.check()
        clip = db.get("clips", cid)
        project = db.get("projects", clip["project_id"]) if clip else None
        if not clip or not project or not project.get("media_path") or not Path(project["media_path"]).exists():
            skipped += 1
            continue
        cdir = clip_dir(project["id"], cid)
        try:
            meta = json.loads((cdir / "preview.json").read_text())
            if (cdir / "preview.mp4").exists() and meta.get("sig") == render.preview_signature(clip, project):
                skipped += 1
                ctx.progress((i + 1) / len(ids))
                continue
        except (OSError, ValueError):
            pass
        ctx.op(f"Preview {i + 1}/{len(ids)}: {clip['title'][:60]}")
        render.render_clip(ctx, project, clip, {}, preview=True,
                           progress=lambda f, i=i: ctx.progress((i + f) / len(ids)))
        done += 1
    return {"rendered": done, "skipped": skipped}


@handler("zip")
def zip_job(ctx: JobContext, job: dict) -> dict:
    p = job["payload"]
    ids = p.get("export_ids") or []
    rows = [db.get("exports", i) for i in ids]
    rows = [r for r in rows if r and Path(r["path"]).exists()]
    if not rows:
        raise RuntimeError("None of the selected exports exist on disk.")
    ctx.stage("rendering", f"Packing {len(rows)} clips into a ZIP")
    out = render.unique_path(EXPORTS_DIR / f"{render.slug(p.get('name') or 'clips', 50)}.zip")
    tmp = out.with_suffix(".zip.part")
    total = sum(Path(r["path"]).stat().st_size for r in rows) or 1
    done = 0
    used: set[str] = set()
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
            for r in rows:
                ctx.check()
                name = Path(r["path"]).name
                k = 2
                while name in used:
                    name = f"{Path(r['path']).stem} ({k}).mp4"
                    k += 1
                used.add(name)
                z.write(r["path"], name)
                done += Path(r["path"]).stat().st_size
                ctx.progress(done / total, f"Added {name}")
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return {"path": str(out), "size": out.stat().st_size, "count": len(rows)}
