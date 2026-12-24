"""Render seven presets with timed ASR from check_scout_speech.py. Includes a real script switch."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
root = HOME / "samples/phase3"
work = root / sys.argv[2]
work.mkdir(exist_ok=False)
os.environ["CLIPFORGE_DATA_DIR"] = str(work)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db, jobs, quick
from app.config import project_dir
from app.pipeline import media, render

db.init_db()
source = next(
    p.parent
    for p in (root / sys.argv[1] / "projects").glob("*/transcript.json")
    if any("2007" in s["text"] for s in json.loads(p.read_text())["segments"])
)
pid = db.new_id()
folder = project_dir(pid)
src = source / "speech.mp4"
shutil.copyfile(source / "transcript.json", folder / "transcript.json")
opts = quick.Options(smart_crop=False, silence=False)
for preset in [
    "viral_bold",
    "minimal",
    "karaoke",
    "gaming",
    "podcast",
    "hindi_bold",
    "cinematic",
]:
    p = {
        **media.probe(src),
        "id": pid,
        "name": "Styles",
        "media_path": str(src),
        "settings": {"quick": opts.model_dump()},
        "analysis": {},
        "caption_style": {
            "preset": preset,
            "caption_script": "original",
            "text_color": "#ffffff",
            "animation_strength": 8,
            "vocabulary": "पश्चम=पश्चिम\nआप्रा=यात्रा",
        },
    }
    c = {
        "id": db.new_id(),
        "project_id": pid,
        "start": 8.6,
        "end": 15.06,
        "title": preset,
    }
    ctx = jobs.JobContext(
        jobs.enqueue("render", "Styles", {}, project_id=pid, clip_id=c["id"])
    )
    res = render.render_clip(ctx, p, c, {"resolution": "720", "quality": "balanced"})
    assert (
        res["vcodec"] == "h264"
        and res["acodec"] == "aac"
        and abs(res["duration"] - 6.46) < 0.1
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            res["path"],
            "-vf",
            r"select=eq(n\,15)+eq(n\,130),crop=720:300:0:758,scale=460:-2,tile=2x1",
            "-frames:v",
            "1",
            str(work / (preset + ".png")),
        ],
        check=True,
    )
    print(preset, res["duration"], res["path"])
