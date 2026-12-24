"""Run against the isolated QA shortcut only."""

import time
import sys
from desktop_qa import api, post, home

url = "https://youtu.be/GsYvgIVEROU"


def preflight():
    assert api.post("quick", json={"source": "http://localhost/"}).status_code == 422
    assert api.post("studio/preferences", json={"discovery": True}).status_code == 422
    assert api.post("studio/cleanup", json={"kind": "temporary"}).status_code == 409
    assert (
        api.post("studio/agent", json={"action": "add", "source": url}).status_code
        == 422
    )
    assert api.get("studio/diagnostics").json()["Database"] == "ok"
    print(
        "Invalid URL, unapproved queue, missing API key and unconfirmed cleanup blocked"
    )
    post("studio/agent", action="start")
    post("studio/agent", action="pause")
    assert api.get("studio/status").json()["state"] == "paused"
    post("studio/agent", action="resume")
    assert api.get("studio/status").json()["state"] == "running"
    post("studio/agent", action="stop")
    print("Pause, resume and stop passed")


def interrupt():
    run = post(
        "quick",
        source=url,
        again=True,
        config={"count": 1, "intelligence": "rules", "profile": "quality"},
    )
    rid = run["id"]
    assert post("quick", source=url, again=True, config={"count": 1})["id"] == rid
    (home / "interrupted.txt").write_text(rid)
    for _ in range(50):
        r = api.get("autopilot/" + rid).json()
        if r["project_id"]:
            break
        time.sleep(0.2)
    print("Active job deduplicated", rid, r["project_id"])


def retry():
    rid = (home / "interrupted.txt").read_text()
    r = api.get("autopilot/" + rid).json()
    assert r["status"] in {"failed", "stopped"}, r["status"]
    new = post("autopilot/" + rid + "/retry")
    print("Retry", rid, r["status"], new["id"], flush=True)
    for _ in range(180):
        job = api.get("autopilot/" + new["id"]).json()
        if job["status"] != "running":
            break
        time.sleep(1)
    assert job["status"] == "completed", job["error"]
    print("Retried successfully", job["folder"])


def duplicate():
    assert post("quick", source=url)["existing"]
    post("studio/agent", action="add", source=url, authorized=True)
    post("studio/agent", action="start")
    for _ in range(24):
        row = next(
            x for x in api.get("studio/queue").json() if x["id"] == "GsYvgIVEROU"
        )
        if row["status"] == "skipped":
            break
        time.sleep(0.5)
    assert row["status"] == "skipped"
    post("studio/agent", action="pause")
    print("Duplicate completed run detected by both Quick Clip and agent")


for name in sys.argv[1:]:
    {
        "check": preflight,
        "interrupt": interrupt,
        "retry": retry,
        "duplicate": duplicate,
    }[name]()
