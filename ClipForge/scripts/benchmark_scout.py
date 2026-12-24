"""Local-only Quick Clip comparison. Reuse a real, already downloaded project in an isolated QA store."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
DATA = HOME / "data"


def run(label, device, extra):
    cached_project = extra.pop("cached_project", None)
    work = HOME / "samples/phase3" / label
    work.mkdir(parents=True, exist_ok=False)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    os.environ.update(
        CLIPFORGE_API_PORT=str(port),
        CLIPFORGE_DATA_DIR=str(work),
        PATH=str(HOME / "bin") + os.pathsep + os.environ["PATH"],
    )
    sys.path.insert(0, str(ROOT / "backend"))
    from app import db

    db.init_db()
    with sqlite3.connect(
        (DATA / "clipforge.db").as_uri() + "?mode=ro", uri=True
    ) as con:
        con.row_factory = sqlite3.Row
        p = dict(
            con.execute(
                "select * from projects where id=?", [cached_project or "6912bd1c98a2"]
            ).fetchone()
        )
    src = work / "projects" / p["id"] / "source.mp4"
    src.parent.mkdir()
    src.hardlink_to(Path(p["media_path"]))
    if cached_project:
        import shutil

        for name in (
            "audio.wav",
            "audio.npz",
            "visual.npz",
            "faces.json",
            "transcript.json",
            "reviews.json",
            "proxy.mp4",
        ):
            old = Path(p["media_path"]).parent / name
            if old.is_file():
                shutil.copyfile(old, src.parent / name)
    p.update(
        media_path=str(src), source_path=str(src), proxy_path=None, thumbnail_path=None
    )
    db.insert("projects", p)
    for kind in ("small", "scout"):
        if not (DATA / "models" / kind).exists():
            continue
        target = work / "models" / kind
        target.mkdir()
        for f in (DATA / "models" / kind).iterdir():
            if f.is_file():
                (target / f.name).hardlink_to(f)
    log = (work / "server.log").open("w")
    proc = subprocess.Popen(
        [sys.executable, "-I", str(ROOT / "backend/run.py")],
        cwd=ROOT / "backend",
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    client = httpx.Client(
        base_url=f"http://127.0.0.1:{port}/api/", trust_env=False, timeout=30
    )
    try:
        for _ in range(120):
            try:
                if client.get("health").is_success:
                    break
            except httpx.ConnectError:
                time.sleep(0.5)
        opts = {
            "output": str(work / "output"),
            "device": device,
            "count": 1,
            "resolution": "720",
            "quality": "balanced",
            **extra,
        }
        started = time.monotonic()
        req = client.post(
            "quick", json={"source": p["source_url"], "config": opts, "again": True}
        )
        if req.is_error:
            raise ValueError(req.text)
        rid = req.json()["id"]
        for _ in range(900):
            r = client.get("autopilot/" + rid).raise_for_status().json()
            if r["status"] != "running":
                break
            time.sleep(1)
        elapsed = time.monotonic() - started
        if r["status"] != "completed":
            print(r.get("error"), r.get("log_tail"))
            raise RuntimeError(r["status"])
        project = db.get("projects", r["project_id"])
        render = db.query("jobs", "project_id=? and kind='render'", [project["id"]])[0]
        a = project["analysis"]
        record = {
            "run": rid,
            "project": project["id"],
            "elapsed": round(elapsed, 2),
            "seconds": r["summary"]["total_seconds"],
            "timings": a["timings"],
            "count": len(r["clips"]),
            "clip_seconds": r["clips"][0]["duration"],
            "encoder": render["result"]["encoder"],
            "whisper": a["whisper_device"],
            "folder": r["folder"],
            "ai": a["ai"],
            "cached_transcript": a.get("transcript_cached"),
        }
        print(json.dumps(record, ensure_ascii=False)[:1200])
        (work / "benchmark.json").write_text(
            json.dumps(record, indent=2), encoding="utf8"
        )
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=12)
        log.close()


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {})
