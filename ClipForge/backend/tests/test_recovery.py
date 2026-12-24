"""Recovery and Unicode regressions, using only conftest's isolated storage."""
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path

import pytest

from app import autopilot, db, jobs, main


@pytest.fixture
def project():
    db.init_db()
    pid = db.new_id()
    db.insert("projects", dict(id=pid, name="हिंदी टेस्ट", status="ready", source_type="local",
                               created_at=db.now(), updated_at=db.now()))
    yield pid
    db.execute("DELETE FROM jobs WHERE project_id=?", [pid])
    db.execute("DELETE FROM projects WHERE id=?", [pid])


def test_retry_completed_job_leaves_project_ready(project):
    job = jobs.enqueue("process", "शब्द", {}, project)
    db.update("jobs", job["id"], {"status": "completed", "result": {"words": 40}})
    assert main.retry_job(job["id"])["result"] == {"words": 40}
    assert db.get("projects", project)["status"] == "ready"


def test_retry_cancelled_is_single_transition(project):
    job = jobs.enqueue("process", "शब्द", {}, project)
    jobs.cancel(job["id"])
    assert main.retry_job(job["id"])["status"] == "queued"
    assert main.retry_job(job["id"])["status"] == "queued"
    assert db.get("jobs", job["id"])["log"].count("----- retry -----") == 1
    assert db.get("projects", project)["status"] == "processing"


def test_old_failed_run_after_success_does_not_export_twice(project, monkeypatch):
    run = dict(id="failed", source="local.mp4", project_id=project)
    monkeypatch.setattr(autopilot, "get", lambda rid: run)
    monkeypatch.setattr(autopilot, "describe", lambda r: {"status": "failed"})
    done = dict(id="done", project_id=project, status="completed", clip_count=1)
    monkeypatch.setattr(autopilot, "list_runs", lambda: [done])
    monkeypatch.setattr(autopilot, "start", lambda *a, **kw: pytest.fail("duplicate export"))
    assert main.retry_run(run["id"])["id"] == done["id"]


def test_unicode_output_log_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(autopilot, "RUN_DIR", tmp_path)
    folder = tmp_path / "क्लिप्स 🎮" / "कैसा रहा मैच"
    folder.mkdir(parents=True)
    title = "शानदार जीत — Player का आखिरी round 🎮"
    log = f"10:05:00 DONE: 1 clips in {folder} | total 36s\n"
    log += "SUMMARY_JSON " + json.dumps({"title": title, "clips": 1}, ensure_ascii=False)
    (tmp_path / "test.log").write_text(log, encoding="utf8")
    item = autopilot.describe(dict(id="test", source="source.mp4", started_at=1,
                                    config={"output": str(folder.parent)}))
    assert Path(item["folder"]) == folder.resolve()
    assert item["title"] == title


def test_interrupted_hindi_checkpoint_retains_complete_chunks(tmp_path):
    from app.pipeline.transcribe import _append_chunk, _read_chunks

    path = tmp_path / "वाक्य 🎬.jsonl"
    chunks = [(0, 6), (6, 12)]
    rec = dict(index=0, start=0, end=6, model="small", requested_language="hi",
               segments=[dict(text="भाई ये क्या हो गया", words=[])])
    good = json.dumps(rec, ensure_ascii=False).encode("utf8") + b"\n"
    path.write_bytes(good + '{"index":1,"text":"टेस्ट'.encode("utf8")[:-1])
    assert _read_chunks(path, chunks, "hi", "balanced", "small") == {0: rec}
    second = dict(rec, index=1, start=6, end=12, segments=[])
    _append_chunk(path, second)
    assert _read_chunks(path, chunks, "hi", "balanced", "small") == {0: rec, 1: second}
    assert not _read_chunks(path, chunks, "en", "balanced", "small")
    assert not _read_chunks(path, chunks, "hi", "balanced", "base")
    assert path.read_bytes().startswith(good)


def test_cache_write_failure_keeps_valid_file(tmp_path):
    from app.pipeline.process import _cached_json, _save_cache

    file = tmp_path / "चेहरे.json"
    _save_cache(file, {"face_ratio": .95})

    def interrupted(part, data):
        part.write_bytes(b"{")
        raise OSError("interrupted write")

    with pytest.raises(OSError):
        _save_cache(file, {}, interrupted)
    assert _cached_json(file, "face_ratio", float) == {"face_ratio": .95}
    assert list(tmp_path.iterdir()) == [file]


@pytest.fixture
def verifier(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    monkeypatch.setenv("PATH", os.environ["PATH"])
    monkeypatch.setenv("LOCALAPPDATA", os.environ.get("LOCALAPPDATA", str(tmp_path)))
    import verify_run
    return verify_run


def test_windows_do_not_cross_cuts(verifier):
    windows = verifier.sync_windows(38, [(3, 5), (17, 23)])
    assert {offset for pos, offset in windows} == {0, 2, 8}
    for pos, offset in windows:
        assert all(pos + offset >= b or pos + offset + 2 <= a for a, b in [(3, 5), (17, 23)])
    with pytest.raises(AssertionError):
        verifier.sync_windows(30, [(2, 4), (3, 5)])


def test_archive_unicode_crc_and_duplicate_member(verifier):
    data = io.BytesIO()
    name, text = "परीक्षण 🎮.txt", "क्या हुआ? — Level 2"
    digest = hashlib.sha256(text.encode()).hexdigest()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(name, text)
    with zipfile.ZipFile(data) as z:
        verifier.check_zip(z, {}, {name: text})
        verifier.check_zip(z, {name: digest})
        with pytest.raises(AssertionError):
            verifier.check_zip(z, {name: "wrong"})
    corrupt = data.getvalue().replace(b"Level 2", b"Level 3")
    with zipfile.ZipFile(io.BytesIO(corrupt)) as z, pytest.raises(AssertionError):
        verifier.check_zip(z, {name: digest})
    with zipfile.ZipFile(data, "a") as z, pytest.warns(UserWarning, match="Duplicate"):
        z.writestr(name, text)
    with zipfile.ZipFile(data) as z, pytest.raises(AssertionError):
        verifier.check_zip(z, {name: digest})


def test_concurrent_retry_only_queues_once(project):
    from concurrent.futures import ThreadPoolExecutor

    job = jobs.enqueue("process", "Retry", {}, project)
    db.update("jobs", job["id"], {"status": "failed", "attempts": 1})
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(jobs.retry, [job["id"]] * 12))
    assert all(row["status"] == "queued" for row in results)
    assert db.get("jobs", job["id"])["log"].count("----- retry -----") == 1


def test_archive_endpoint_unicode_metadata_and_cleanup(tmp_path, monkeypatch, verifier):
    from fastapi.testclient import TestClient

    # Exercise the actual archive route on a real QA export, never user media.
    fixture = verifier.HOME / "QA Desktop टेस्ट/Videos/ClipScout AI"
    source = next(fixture.glob("Weekly Address Cutting the Deficit*/clip_001.mp4"), None)
    if not source:
        pytest.skip("Desktop QA recording not installed")
    rid = "localtest"
    name = "clip_१.mp4"
    title = "हिंदी क्लिप — Test 🎬"
    folder = tmp_path / "मेरे वीडियो" / "क्लिप्स"
    (folder / "metadata").mkdir(parents=True)
    import shutil
    shutil.copyfile(source, folder / name)
    (folder / "metadata/clip_१.json").write_text(json.dumps({"title": title}, ensure_ascii=False), encoding="utf8")
    monkeypatch.setattr(autopilot, "RUN_DIR", tmp_path)
    monkeypatch.setattr(autopilot, "RUNS_FILE", tmp_path / "runs.json")
    autopilot._save({rid: dict(id=rid, source=str(source), started_at=1, config={"output": str(folder.parent)})})
    (tmp_path / f"{rid}.log").write_text(f"10:05:00 DONE: 1 clips in {folder} | total 36s\n", encoding="utf8")
    client = TestClient(main.app, base_url="http://127.0.0.1:8000")
    url = f"/api/autopilot/{rid}/archive"
    assert client.get(url, params={"files": name + ",missing.mp4"}).status_code == 404
    response = client.get(url, params={"files": name, "metadata": "true"})
    assert response.status_code == 200, response.text[:150]
    with source.open("rb") as f, zipfile.ZipFile(io.BytesIO(response.content)) as z:
        verifier.check_zip(z, {name: hashlib.file_digest(f, "sha256").hexdigest()}, {"clip_१.txt": title})
    assert not list(main.TMP_DIR.glob("*.zip"))
