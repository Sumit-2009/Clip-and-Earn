"""Exercise restart recovery from the interrupted desktop QA fixture, never the live app.

Every invocation gets a new local directory, backend and port. No app restart,
URL download, or writes to the original database, test projects or exports.
"""
import argparse
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

import verify_run

BASE = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
QA = BASE / "QA Desktop टेस्ट"
PACKAGE = BASE.parent / "Programs/ClipScout AI QA टेस्ट"
PROJECT = "b1b46a265895"
JOB = "e65f470a9829"
RUN = "5ce4d967da"
PREVIOUS = ("fa29d067a9", "6cc50a144f")


def relocate(value, home):
    # Both raw paths in logs and JSON-escaped paths occur in the same file.
    for ascii_only in (True, False):
        def quoted(path):
            return json.dumps(str(path), ensure_ascii=ascii_only)[1:-1]
        value = value.replace(quoted(QA), quoted(home))
    return value.replace(str(QA), str(home))


def snapshot(home):
    data = home / "data"
    data.mkdir()
    path = QA / "data/clipforge.db"
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(data / path.name) as db:
        src.backup(db)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        active = db.execute("SELECT id,project_id,status,attempts FROM jobs WHERE status NOT IN "
                            "('completed','failed','cancelled')").fetchall()
        assert active == [(JOB, PROJECT, "transcribing", 1)], active
        assert all(url in {"https://www.youtube.com/watch?v=" + vid for vid in ("GsYvgIVEROU", "V1fA9-SryzY")}
                   for (url,) in db.execute("SELECT source_url FROM projects"))
        for table in ("projects", "jobs", "clips", "exports", "preferences", "agent"):
            rows = db.execute(f"SELECT rowid,* FROM {table}")
            columns = [c[0] for c in rows.description]
            for row in rows.fetchall():
                for name, value in zip(columns[1:], row[1:]):
                    if isinstance(value, str) and (new := relocate(value, home)) != value:
                        db.execute(f'UPDATE {table} SET "{name}"=? WHERE rowid=?', (new, row[0]))
        db.execute("INSERT OR REPLACE INTO preferences VALUES('state','stopped')")
        media = db.execute("SELECT media_path FROM projects WHERE id=?", (PROJECT,)).fetchone()[0]
        assert Path(media) == data / "projects" / PROJECT / "source.mp4"
    for sub in ("data/projects", "data/autoclip", "data/autopilot", "Videos"):
        shutil.copytree(QA / sub, home / sub)
    for sub in ("autoclip", "autopilot"):
        for p in (data / sub).rglob("*"):
            if p.suffix in {".json", ".log"}:
                p.write_text(relocate(p.read_text(encoding="utf8"), home), encoding="utf8")
    out = home / "Videos/ClipScout AI"
    assert Path(verify_run.read(data / f"autoclip/{PROJECT}/state.json")["out_root"]) == out
    assert Path(verify_run.read(data / "autopilot/runs.json")[RUN]["config"]["output"]) == out
    assert Path(media).is_file()


def exercise(api, home, checkout):
    def get(path):
        return api.get(path).raise_for_status().json()

    assert Path(get("studio/status")["preferences"]["output"]).is_relative_to(home)
    assert get("jobs/" + JOB)["operation"] == "Interrupted"
    route = "autopilot/" + RUN
    assert get(route)["status"] == "failed"
    assert api.get(route + "/archive").status_code == 409
    new = api.post(route + "/retry").raise_for_status().json()
    assert new["project_id"] == PROJECT
    print("Recovered interrupted job", JOB, "run", new["id"], flush=True)
    url = "autopilot/" + new["id"]
    last = None
    for _ in range(600):
        item = get(url)
        stage = item.get("stage"), item.get("phase")
        if stage != last:
            print(stage, flush=True)
            last = stage
        if item["status"] != "running":
            break
        time.sleep(1)
    assert item["status"] == "completed", item.get("error")
    assert item["clip_count"] == 1 and Path(item["folder"]).is_relative_to(home)
    print(item["folder"], flush=True)
    assert api.get(url + "/archive?files=missing.mp4").status_code == 404
    with sqlite3.connect((home / "data/clipforge.db").as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT status,attempts FROM jobs WHERE id=?", (JOB,)).fetchone() == ("completed", 2)
        assert db.execute("SELECT count(*) FROM jobs WHERE kind='process' AND project_id=?", (PROJECT,)).fetchone() == (1,)
    if checkout:
        assert 0 < item["summary"]["total_seconds"] <= time.time() - new["started_at"] + 2
        assert api.post(route + "/retry").raise_for_status().json()["id"] == new["id"]
        assert api.post("jobs/" + JOB + "/retry").raise_for_status().json()["status"] == "completed"
        assert get("projects/" + PROJECT)["status"] == "ready"
        print("Stale retries preserved the completed project")
    for rid in (new["id"], *PREVIOUS):
        verify_run.check(rid)
    assert not list((home / "data/tmp").glob("*.zip"))


def main(checkout):
    home = Path(tempfile.mkdtemp(prefix="QA जाँच ", dir=BASE))
    print("Isolated QA", home, flush=True)
    snapshot(home)
    if checkout:
        # Simulate an interrupted final write in this fresh fixture only.
        project = home / "data/projects" / PROJECT
        for name in ("transcript.json", "faces.json", "visual.npz", "transcript.chunks.jsonl"):
            with (project / name).open("xb") as f:
                f.write('{"text":"जाँच'.encode("utf8")[:-1])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    verify_run.HOME, verify_run.DATA = home, home / "data"
    (home / "services.json").write_text(json.dumps({"api": port}), encoding="utf8")
    app = Path(__file__).resolve().parents[1] if checkout else PACKAGE
    env = dict(os.environ, CLIPFORGE_DATA_DIR=str(home / "data"), CLIPSCOUT_HOME=str(home),
               CLIPSCOUT_LOGIN_AGENT="0", CLIPSCOUT_DESKTOP="1", CLIPSCOUT_VIDEOS=str(home / "Videos"),
               CLIPSCOUT_SPEECH=str(PACKAGE / "speech/small"), HF_HUB_OFFLINE="1",
               CLIPSCOUT_LLAMA=str(PACKAGE / "llama/llama-server.exe"), CLIPFORGE_API_PORT=str(port),
               CLIPFORGE_UI_PORT="3099", PATH=str(PACKAGE / "bin") + os.pathsep + os.environ["PATH"])
    with (home / "backend.log").open("xb") as log, httpx.Client(
        base_url=f"http://127.0.0.1:{port}/api/", timeout=90, trust_env=False
    ) as api:
        proc = subprocess.Popen([PACKAGE / "python/python.exe", "-I", "-B", "-X", "utf8", "-u", app / "backend/run.py"],
                                cwd=app / "backend", env=env, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError(f"Test worker exited. See {log.name}")
                try:
                    if api.get("health").is_success:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(.25)
            else:
                raise TimeoutError(log.name)
            exercise(api, home, checkout)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=20)
    print("Recovery verified", home)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkout", action="store_true", help="Check working tree with the packaged runtime")
    main(parser.parse_args().checkout)
