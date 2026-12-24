"""Controlled edit check. Cue zoom at a measured word, without calling it an inferred reaction."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from verify_run import HOME, sync

source = HOME / "data/projects/c101809bf7a0"
work = HOME / "samples/phase3" / sys.argv[1]
work.mkdir(exist_ok=False)
os.environ["CLIPFORGE_DATA_DIR"] = str(work)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db, jobs, quick
from app.config import project_dir
from app.pipeline import media, render

db.init_db()
src = source / "source.mp4"
pid = db.new_id()
folder = project_dir(pid)
shutil.copyfile(source / "transcript.json", folder / "transcript.json")
tr = json.loads((folder / "transcript.json").read_text(encoding="utf8"))
w = next(w for seg in tr["segments"] for w in seg["words"] if "unexpected" in w["w"])
opts = quick.Options(silence=False, noise_reduction=True, hook_overlay=True)
p = {
    **media.probe(src),
    "id": pid,
    "name": "Word cue",
    "media_path": str(src),
    "settings": {"quick": opts.model_dump()},
    "analysis": {},
    "caption_style": {"preset": "viral_bold"},
}
c = {
    "id": db.new_id(),
    "project_id": pid,
    "start": 5.15,
    "end": 26,
    "title": "Word cue",
    "social": {
        "analysis": {"reaction_time": w["s"]},
        "overlay": "an unexpected expense",
    },
}
ctx = jobs.JobContext(
    jobs.enqueue("render", "Edit QA", {}, project_id=pid, clip_id=c["id"])
)
res = render.render_clip(ctx, p, c, {"resolution": "720", "quality": "balanced"})
print(res)
print(sync(src, res["path"], c["start"], 5), sync(src, res["path"], c["start"], 16))
subprocess.run(
    [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        res["path"],
        "-vf",
        "fps=1/2,scale=225:400,tile=5x1",
        "-q:v",
        "2",
        "-frames:v",
        "1",
        str(work / "check.jpg"),
    ],
    check=True,
)
assert res["zoom_at"] is not None
