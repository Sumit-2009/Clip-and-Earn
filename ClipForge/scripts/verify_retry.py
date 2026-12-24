"""Windows integration check. Run against a permitted local MP4 with at least 65s of speech."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"


def exercise(source, scratch):
    from fastapi.testclient import TestClient

    os.environ["CLIPFORGE_DATA_DIR"] = str(scratch / "data")
    os.environ["PATH"] = str(HOME / "bin") + os.pathsep + os.environ["PATH"]
    sys.path.insert(0, str(ROOT / "backend"))
    from app.config import MODELS_DIR
    from app.main import app

    small = MODELS_DIR / "small"
    small.mkdir()
    for file in (HOME / "data/models/small").iterdir():
        if file.is_file():
            (small / file.name).hardlink_to(file)

    src = scratch / "retry.mp4"
    with source.open("rb") as f:
        src.write_bytes(f.read(64))
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        def wait(jid):
            for _ in range(360):
                job = api.get(f"/api/jobs/{jid}").json()
                if job["status"] in ("failed", "completed", "cancelled"):
                    print(job["kind"], job["attempts"], job["status"], (job.get("error") or "")[:100], job["result"])
                    return job
                time.sleep(.5)
            raise TimeoutError(jid)

        proj = api.post("/api/projects", json={"source": {"type": "path", "path": str(src)},
                        "skip_previews": True, "settings": {"clip_count": 1}}).raise_for_status().json()
        jid = proj["job"]["id"]
        assert wait(jid)["status"] == "failed"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "12", "-i", source, "-t", "51",
                        "-c:v", "copy", "-c:a", "aac", src], check=True)
        api.post(f"/api/jobs/{jid}/retry").raise_for_status()
        job = wait(jid)
        assert job["status"] == "completed" and job["attempts"] == 2
        proj = api.get("/api/projects/" + proj["id"]).json()
        print({k: proj["analysis"][k] for k in ("words", "language", "whisper_device", "whisper_model")})
        base = "/api/clips/" + proj["clips"][0]["id"]
        preview = api.post(base + "/preview").raise_for_status().json()
        assert wait(preview["id"])["status"] == "completed"
        export = api.post(base + "/export", json={"options": {"encoder": "x264", "resolution": "480",
                                                               "quality": "small"}}).raise_for_status().json()
        assert wait(export["id"])["result"]["encoder"] == "libx264"
        assert not list((scratch / "data/tmp").glob("render_*"))
        assert src.exists()


if __name__ == "__main__":
    if len(sys.argv) == 2:
        # Let the Windows worker threads release their SQLite handles before cleanup.
        with tempfile.TemporaryDirectory(prefix="cf-retry-", dir=HOME) as tmp:
            subprocess.run([sys.executable, "-I", __file__, sys.argv[1], tmp], check=True)
        assert not Path(tmp).exists()
        print("Retry, preview, CPU render and isolated cleanup passed")
    elif len(sys.argv) == 3:
        exercise(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        raise SystemExit("Pass an authorized MP4 as the only argument.")
