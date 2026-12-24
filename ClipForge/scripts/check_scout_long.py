"""Stress test the chunk boundary with one permitted address repeated four times."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
WORK = HOME / "samples/phase3" / sys.argv[1]
WORK.mkdir(exist_ok=False)
os.environ["CLIPFORGE_DATA_DIR"] = str(WORK)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import itertools

from app import db, jobs, quick
from app.config import project_dir
from app.pipeline import process

db.init_db()
models = WORK / "models/small"
models.mkdir()
for f in (HOME / "data/models/small").iterdir():
    if f.is_file():
        (models / f.name).hardlink_to(f)

pid = db.new_id()
folder = project_dir(pid)
src = folder / "repeated.mp4"
subprocess.run(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-stream_loop",
        "3",
        "-i",
        str(HOME / "data/projects/6912bd1c98a2/source.mp4"),
        "-map",
        "0:v",
        "-map",
        "0:a",
        "-c",
        "copy",
        str(src),
    ],
    check=True,
)
opts = quick.Options(profile="fast", intelligence="rules")
db.insert(
    "projects",
    {
        "id": pid,
        "name": "Repetition test",
        "status": "processing",
        "meta": {},
        "source_type": "local",
        "media_path": str(src),
        "source_path": str(src),
        "settings": {
            "quick": opts.model_dump(),
            "language": "auto",
            "clip_count": 5,
            "min_duration": 20,
            "max_duration": 60,
        },
        "caption_style": {},
        "analysis": {},
        "created_at": db.now(),
        "updated_at": db.now(),
    },
)
ctx = jobs.JobContext(jobs.enqueue("process", "Long test", {}, project_id=pid))
start = time.monotonic()
process.process_project(ctx, {"project_id": pid, "payload": {"skip_previews": True}})
p = db.get("projects", pid)
clips = db.query("clips", "project_id=?", [pid], order="start")
period = p["duration"] / 4
print(
    pid,
    "elapsed",
    round(time.monotonic() - start, 2),
    "duration",
    p["duration"],
    "period",
    period,
)
print(p["analysis"]["timings"], p["analysis"]["words"], p["analysis"]["candidates"])
for c in clips:
    print(c["start"], c["end"], round(c["start"] % period, 1), c["title"])
ends = [
    json.loads(line)["end"]
    for line in (folder / "transcript.chunks.jsonl").read_text().splitlines()
]
print("chunk ends", ends)
assert len(ends) >= 2 and abs(ends[-1] - p["duration"]) < 1
assert all(a["end"] <= b["start"] for a, b in itertools.pairwise(clips))
assert len({c["title"] for c in clips}) == len(clips)
assert all(int(c["start"] / period) == int(c["end"] / period) for c in clips)
