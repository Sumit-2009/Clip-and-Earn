import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture(scope="module")
def client():
    db.init_db()
    # no `with`: the lifespan (worker threads, hardware probing) is not needed for these tests
    return TestClient(app, base_url="http://127.0.0.1:8000")


def test_health(client):
    assert client.get("/api/health").json()["ok"] is True


def test_foreign_host_header_is_rejected(client):
    """DNS-rebinding guard: a web page that resolves its own domain to 127.0.0.1 must be refused."""
    r = client.get("/api/health", headers={"host": "evil.example.com"})
    assert r.status_code == 403


def test_cors_only_allows_local_ui(client):
    ok = client.get("/api/health", headers={"origin": "http://localhost:3000"})
    bad = client.get("/api/health", headers={"origin": "https://example.com"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in bad.headers


def test_options_expose_presets_and_safe_areas(client):
    o = client.get("/api/options").json()
    assert {"reels", "shorts", "tiktok", "square", "landscape"} <= set(o["platforms"])
    assert o["platforms"]["shorts"]["aspect"] == "9:16"
    assert o["default_edit"]["aspect"] == "9:16"
    assert set(o["safe_areas"]) == {"9:16", "1:1", "16:9"}
    assert any(p["id"] == "gaming" for p in o["caption_presets"])


def test_settings_never_return_raw_keys(client):
    client.put("/api/settings", json={"ai": {"openai_api_key": "sk-test-abcdef9876"}})
    s = client.get("/api/settings").json()
    assert s["ai"]["openai_api_key"] == "••••9876" and s["ai"]["openai_api_key_set"]
    client.delete("/api/settings/secret/openai_api_key")


def test_invalid_url_is_rejected(client):
    r = client.post("/api/sources/inspect", json={"url": "not a url"})
    assert r.status_code == 422


def test_upload_rejects_non_video(client):
    r = client.put("/api/uploads/abcdef123?filename=evil.exe", content=b"MZ")
    assert r.status_code == 422


def test_unknown_ids_are_404(client):
    assert client.get("/api/projects/doesnotexist").status_code == 404
    assert client.get("/api/clips/doesnotexist").status_code == 404


def test_create_project_from_missing_path_is_422(client):
    r = client.post("/api/projects", json={"source": {"type": "path", "path": "Z:/nope/missing.mp4"}})
    assert r.status_code == 422
