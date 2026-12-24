"""Check measured pause removal and caption timing with a local authorized talking video.
Pass a Phase 1 or 2 project directory. All writes use an isolated temporary directory.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from verify_run import HOME, sync


def test_render(source: Path, work: Path) -> None:
    os.environ["CLIPFORGE_DATA_DIR"] = str(work)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app import db, jobs, quick
    from app.config import project_dir
    from app.pipeline import audio_analysis, media, render

    db.init_db()
    pid = db.new_id()
    folder = project_dir(pid)
    fixture = folder / "pause.mp4"
    # Mute one known interval of the original. Check that A/V on either side still aligns.
    media.run_ffmpeg(["-i", str(source / "source.mp4"), "-t", "28", "-c:v", "copy",
                      "-af", "volume=0:enable='between(t,10,14)'", "-c:a", "aac", str(fixture)])
    wav = folder / "audio.wav"
    media.extract_audio(fixture, wav, None, 28)
    audio_analysis.save(folder / "audio.npz", audio_analysis.analyze(wav))
    tr = json.loads((source / "transcript.json").read_text(encoding="utf8"))
    for seg in tr["segments"]:
        seg["words"] = [w for w in seg["words"] if w["e"] <= 10 or w["s"] >= 14]
    (folder / "transcript.json").write_text(json.dumps(tr), encoding="utf8")
    opts = quick.Options(smart_crop=False, aspect="16:9", resolution="720")
    p = {**media.probe(fixture), "id": pid, "name": "Pause check", "media_path": str(fixture),
         "settings": {"quick": opts.model_dump()}, "analysis": {}, "caption_style": {"animation": "pop"}}
    c = {"id": db.new_id(), "project_id": pid, "start": 0, "end": 28, "title": "Pause check"}
    ctx = jobs.JobContext(jobs.enqueue("render", "Pause verification", {}, project_id=pid, clip_id=c["id"]))
    res = render.render_clip(ctx, p, c, {"encoder": "x264", "resolution": "720", "quality": "small"})
    delta = res["removed_seconds"]
    assert 3 < delta < 4.5, delta
    assert abs(28 - res["duration"] - delta) < .1 and (res["width"], res["height"]) == (1280, 720)
    print("After cut", res["duration"], "removed", delta)
    print("Audio sync", sync(fixture, res["path"], 0, 6), sync(fixture, res["path"], delta, 16))
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", res["path"], "-f", "null", "-"], check=True)
    assert not list((work / "tmp").glob("render_*"))
    print("Pause check passed")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        with tempfile.TemporaryDirectory(prefix="scout-check-", dir=HOME) as tmp:
            subprocess.run([sys.executable, __file__, sys.argv[1], tmp], check=True)
    else:
        test_render(Path(sys.argv[1]), Path(sys.argv[2]))
