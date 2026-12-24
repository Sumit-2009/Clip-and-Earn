"""Local QA only. Two permitted examples from the existing Phase 3 test corpus."""

import os, sys, sqlite3, json, time, subprocess, threading
from pathlib import Path
import httpx, psutil

base = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
home = base / "QA Desktop टेस्ट"
data = home / "data"
service = json.loads((home / "desktop-service.json").read_text())
api = httpx.Client(
    base_url=f"http://127.0.0.1:{service['api']}/api/", timeout=90, trust_env=False
)
assert str(home) in api.get("studio/status").json()["preferences"]["output"]
os.environ["CLIPFORGE_DATA_DIR"] = str(data)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import db


def seed():
    with sqlite3.connect(
        (base / "data/clipforge.db").as_uri() + "?mode=ro", uri=True
    ) as source:
        source.row_factory = sqlite3.Row
        for pid in (
            ("c101809bf7a0",)
            if "second" in sys.argv
            else ("6912bd1c98a2", "c101809bf7a0")
        ):
            p = dict(
                source.execute("SELECT * FROM projects WHERE id=?", [pid]).fetchone()
            )
            if db.get("projects", pid):
                continue
            dest = data / "projects" / pid / "source.mp4"
            dest.parent.mkdir(exist_ok=True)
            if not dest.exists():
                import shutil

                shutil.copyfile(p["media_path"], dest)
            p.update(
                media_path=str(dest),
                source_path=str(dest),
                proxy_path=None,
                thumbnail_path=None,
                analysis="{}",
            )
            db.insert("projects", p)
            print(p["source_url"], p["duration"])


def post(path, **body):
    r = api.post(path, json=body)
    if not r.is_success:
        raise RuntimeError(r.text[:400])
    return r.json()


def monitor(stop, samples):
    root = psutil.Process(service["backend"]).parent()
    while not stop.is_set():
        ram = 0
        for p in [root, *root.children(recursive=True)]:
            try:
                ram += p.memory_info().rss
            except psutil.Error:
                pass
        gpu = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=memory.used,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            text=True,
        )
        samples.append(
            [
                round(ram / 2**20),
                *map(int, gpu.strip().split(",")),
                sum(f.stat().st_size for f in (data / "tmp").rglob("*") if f.is_file())
                // 2**20,
            ]
        )
        stop.wait(0.8)


def run(tag):
    samples = []
    stop = threading.Event()
    thread = threading.Thread(target=monitor, args=(stop, samples), daemon=True)
    thread.start()
    t = time.monotonic()
    url = "https://youtu.be/GsYvgIVEROU"
    if tag == "agent":
        url = "https://youtu.be/V1fA9-SryzY"
        post("studio/preferences", niche="Interviews", profile="fast")
        post("studio/agent", action="add", source=url, authorized=True)
        post("studio/agent", action="start")
        for _ in range(40):
            detail = api.get("studio/queue").json()[0]
            if detail["run"]:
                break
            time.sleep(0.5)
        rid = detail["run"]
    elif tag == "watch":
        rid = sys.argv[2]
    else:
        conf = {
            "intelligence": "rules",
            "device": "gpu",
            "count": 1,
            "resolution": "720",
            "quality": "balanced",
        }
        if tag == "cpu":
            conf.update(profile="fast", device="cpu", count=1, preset="minimal")
        if tag == "restyle":
            conf.update(preset="cinematic")
        rid = post("quick", source=url, again=True, config=conf)["id"]
    print("Monitoring", rid, flush=True)
    for _ in range(1200):
        run = api.get("autopilot/" + rid).raise_for_status().json()
        if run["status"] != "running":
            break
        time.sleep(0.5)
    stop.set()
    thread.join()
    if run["status"] != "completed":
        print(run["error"], run["log_tail"][-1100:])
        raise RuntimeError(run["status"])
    p = db.get("projects", run["project_id"])
    a = p["analysis"]
    renders = [
        j["result"]
        for j in db.query("jobs", "project_id=? AND kind='render'", [p["id"]])
    ]
    rec = {
        "elapsed": round(time.monotonic() - t, 2),
        "id": rid,
        "project": p["id"],
        "source_seconds": p["duration"],
        "count": run["clip_count"],
        "summary_seconds": run["summary"]["total_seconds"],
        "timings": a["timings"],
        "device": a["whisper_device"],
        "cached": a.get("transcript_cached"),
        "ai": a["ai"],
        "render": [[r.get("encoder"), r.get("timings")] for r in renders],
        "initial": samples[0],
        "peaks": list(map(max, zip(*samples))),
        "last": samples[-1],
        "folder": run["folder"],
    }
    (home / (tag + ".json")).write_text(json.dumps(rec, indent=2), encoding="utf8")
    print(json.dumps(rec))
    if tag == "agent":
        time.sleep(4)
        print(api.get("studio/queue").json())
        post("studio/agent", action="stop")


if __name__ == "__main__":
    for tag in sys.argv[1:]:
        if tag in ("seed", "second"):
            seed()
        elif tag == "verify":
            import verify_run

            verify_run.HOME = home
            verify_run.DATA = data
            (home / "services.json").write_text(json.dumps(service))
            verify_run.check(sys.argv[2])
            break
        else:
            run(tag)
            if tag == "watch":
                break
