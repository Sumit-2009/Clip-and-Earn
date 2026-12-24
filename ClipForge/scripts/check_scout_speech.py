"""Use licensed speech + waveform visuals to check the real ASR, selection, ASS and export paths."""

import json
import os
import subprocess
import sys
from pathlib import Path

HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
SAMPLES = HOME / "samples"
WORK = SAMPLES / "phase3" / sys.argv[1]
WORK.mkdir(exist_ok=False)
os.environ["CLIPFORGE_DATA_DIR"] = str(WORK)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db, jobs, quick
from app.config import project_dir
from app.pipeline import process, render, script_text

db.init_db()
models = WORK / "models/small"
models.mkdir()
for f in (HOME / "data/models/small").iterdir():
    if f.is_file():
        (models / f.name).hardlink_to(f)

for name, lang, preset, script in (
    ("natural-hi", "hi", "hindi_bold", "original"),
    ("natural-mix", "hinglish", "viral_bold", "roman"),
):
    pid = db.new_id()
    folder = project_dir(pid)
    src = folder / "speech.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(SAMPLES / (name + ".wav")),
            "-filter_complex",
            "[0:a]showwaves=s=960x540:mode=cline:rate=25:colors=0xa78bfa,format=yuv420p[v]",
            "-map",
            "[v]",
            "-map",
            "0:a",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            str(src),
        ],
        check=True,
    )
    opts = quick.Options(
        language=lang,
        preset=preset,
        caption_script=script,
        intelligence="rules",
        count=1,
    )
    style = {
        "preset": preset,
        "caption_script": script,
        "animation_strength": 8,
        "emphasis": True,
    }
    db.insert(
        "projects",
        {
            "id": pid,
            "name": name,
            "status": "processing",
            "meta": {},
            "source_type": "local",
            "media_path": str(src),
            "source_path": str(src),
            "settings": {
                "quick": opts.model_dump(),
                "language": lang,
                "clip_count": 1,
                "min_duration": 20,
                "max_duration": 60,
            },
            "caption_style": style,
            "analysis": {},
            "created_at": db.now(),
            "updated_at": db.now(),
        },
    )
    ctx = jobs.JobContext(jobs.enqueue("process", "Speech QA", {}, project_id=pid))
    process.process_project(
        ctx, {"project_id": pid, "payload": {"skip_previews": True}}
    )
    p = db.get("projects", pid)
    c = db.query("clips", "project_id=?", [pid])[0]
    print(
        pid,
        c["start"],
        c["end"],
        script_text.display(c["transcript"], style),
        flush=True,
    )
    ctx = jobs.JobContext(
        jobs.enqueue("render", "Speech QA", {}, project_id=pid, clip_id=c["id"])
    )
    r = render.render_clip(ctx, p, c, {"quality": "balanced", "filename": name})
    print(json.dumps(r), flush=True)
    (WORK / (name + ".json")).write_text(json.dumps(r))
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-xerror", "-i", r["path"], "-f", "null", "-"],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            r["path"],
            "-vf",
            "fps=1/5,scale=270:480,tile=4x1",
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(WORK / (name + ".jpg")),
        ],
        check=True,
    )
