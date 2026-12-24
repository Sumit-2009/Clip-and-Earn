"""Desktop checks use conftest's independent SQLite and filesystem root."""

import os
import sqlite3

import pytest
from fastapi import HTTPException
from app import db, quick, settings_store, studio


@pytest.fixture
def workspace():
    db.init_db()
    db.execute("DELETE FROM agent")
    db.execute("DELETE FROM preferences")
    studio.set_state("stopped")
    yield
    db.execute("DELETE FROM agent")
    db.execute("DELETE FROM preferences")
    studio.active_state = "stopped"


def test_migration_and_backup(tmp_path, monkeypatch):
    path = tmp_path / "previous.db"
    con = sqlite3.connect(path)
    con.executescript(
        "CREATE TABLE projects (id TEXT PRIMARY KEY,created_at REAL,status TEXT); INSERT INTO projects VALUES('test',0,'ready');"
    )
    monkeypatch.setattr(db, "DB_PATH", path)
    monkeypatch.setattr(db, "conn", lambda: con)
    db.init_db()
    db.init_db()
    assert con.execute("PRAGMA user_version").fetchone()[0] == 5
    assert len(list(tmp_path.glob("before-desktop-*.db"))) == 1
    backup = sqlite3.connect(next(tmp_path.glob("before-desktop-*.db")))
    assert backup.execute("select id from projects").fetchone()[0] == "test"
    backup.close()
    con.close()


def test_settings_protected_and_atomic(tmp_path, monkeypatch):
    file = tmp_path / "settings.json"
    monkeypatch.setattr(settings_store, "SETTINGS_PATH", file)
    token = "offline-fixture-for-settings"
    settings_store.save({"ai": {"youtube_api_key": token}})
    assert settings_store.load()["ai"]["youtube_api_key"] == token
    assert token not in str(settings_store.public_settings())
    if os.name == "nt":
        assert token not in file.read_text()
    assert not file.with_suffix(".new").exists()
    settings_store.clear_secret("ai", "youtube_api_key")
    assert not settings_store.public_settings()["ai"]["youtube_api_key_set"]


def test_queue_requires_explicit_approval(workspace):
    with pytest.raises(HTTPException):
        studio.command(studio.Action(action="add", source="youtu.be/GsYvgIVEROU"))
    with pytest.raises(HTTPException):
        studio.command(studio.Action(action="add", source="file:///bad", authorized=True))
    assert studio.queue() == []


def test_queue_lifecycle_and_duplicates(workspace):
    row = studio.Action(action="add", source="youtu.be/GsYvgIVEROU?t=15", authorized=True)
    studio.command(row)
    with pytest.raises(HTTPException):
        studio.command(row)
    for op, state in [("start", "running"), ("pause", "paused"), ("resume", "running"), ("stop", "stopped")]:
        assert studio.command(studio.Action(action=op))["state"] == state
        assert db.scalar("SELECT value FROM preferences WHERE id='state'") == state
    assert len(studio.queue()) == 1
    assert studio.queue()[0]["status"] == "queued"


def test_no_background_discovery_without_key(workspace, tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_PATH", tmp_path / "empty.json")
    with pytest.raises(HTTPException):
        studio.configure({"discovery": True})
    assert studio.preferences()["discovery"] is False


def test_profile_and_path(workspace, tmp_path):
    studio.configure({"output": str(tmp_path / "मेरे videos"), "profile": "fast"})
    assert studio.preferences()["profile"] == "fast"
    assert studio.preferences()["output"].endswith("मेरे videos")
    for invalid in [{"output": "../bad"}, {"profile": "turbo"}, {"interval": 0}]:
        with pytest.raises(HTTPException):
            studio.configure(invalid)


def test_cleanup_requires_approval(workspace):
    with pytest.raises(HTTPException):
        studio.clean({"kind": "source", "id": "../../bad"})
    studio.set_state("running")
    with pytest.raises(HTTPException):
        studio.clean({"kind": "cache", "confirmed": True})


def test_hash_same_size_replacement(tmp_path, monkeypatch):
    from app.pipeline import transcribe

    monkeypatch.setattr(transcribe, "_resolve", lambda cfg: ("small", "cpu", "int8"))
    f = tmp_path / "file"
    f.write_bytes(b"one")
    prev = quick.cache_key(f)
    f.write_bytes(b"two")
    assert prev != quick.cache_key(f)


def test_detect_face_in_unicode_install(tmp_path, monkeypatch):
    import numpy as np
    import threading
    from app.pipeline import faces

    path = tmp_path / "परीक्षण फ़ोल्डर" / "yunet.onnx"
    path.parent.mkdir()
    path.write_bytes(faces.YUNET.read_bytes())
    monkeypatch.setattr(faces, "YUNET", path)
    monkeypatch.setattr(faces, "_tls", threading.local())
    assert faces.detect(np.zeros((320, 320, 3), np.uint8)) == []
    assert faces._tls.kind == "yunet"
