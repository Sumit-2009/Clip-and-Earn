"""Checks for the personal Windows profile. Uses conftest's isolated data directory."""
import pytest
from fastapi.testclient import TestClient

from app import db, hardware
from app.main import app
from app.pipeline import captions, importer, moments


def test_profile():
    c = TestClient(app, base_url="http://127.0.0.1:8000")
    options = c.get("/api/options").json()
    defaults = options["default_project_settings"]
    assert (defaults["min_duration"], defaults["max_duration"]) == (20, 60)
    assert 3 <= defaults["clip_count"] <= 5
    assert {"auto", "en", "hi", "hinglish"} <= set(options["languages"])


@pytest.mark.parametrize("url", ["not a link", "https://user:pass@host.invalid/video", "file:///video.mp4"])
def test_invalid_links(url):
    with pytest.raises(importer.ImportRefused):
        importer.validate_url(url)


def test_hindi_caption_and_scoring():
    words = [{"w": " क्या", "s": 0, "e": .4}, {"w": " बात", "s": .4, "e": .8},
             {"w": " है।", "s": .8, "e": 1.1}, {"w": " Clutch!", "s": 1.2, "e": 1.9}]
    assert len(moments.build_sentences(words)) == 2
    assert moments.RX["surprise"].search("क्या बात है")
    assert moments.RX["win"].search("match jeet gaye")
    assert moments.RX["gaming"].search("cover de")
    style = captions.preset("gaming")
    pages = captions.layout(words, 0, 2, style)
    ass = captions.to_ass(pages, style, 1080, 1920)
    assert len(pages) == 2 and "Nirmala UI" in ass and "CLUTCH" in ass and "बात" in ass
    assert ass.count("Dialogue:") == len(words)


def test_invalid_upload_and_origin():
    db.init_db()
    c = TestClient(app, base_url="http://127.0.0.1:8000")
    assert c.post("/api/projects", json={"source": {"type": "upload", "upload_id": ".."}}).status_code == 422
    assert c.post("/api/projects", json={"source": {"type": "url", "url": "bad"}}).status_code == 422
    assert c.post("/api/autopilot", headers={"origin": "https://example.org"}, json={}).status_code == 403


def test_encoder_aliases():
    for name in ("libx264", "x264"):
        assert hardware.best_encoder(name) == "libx264"
