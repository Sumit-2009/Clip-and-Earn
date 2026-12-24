import json

from app import settings_store
from app.pipeline import social

TEXT = ("Have you ever noticed that the most successful people have boring routines? "
        "They wake up at the same time. Discipline is not exciting, but it works.")


def test_generate_builds_metadata_from_transcript():
    m = social.generate(TEXT, ["hook"], "motivation", False, "My Podcast")
    assert m["title"] and len(m["title"]) <= 61
    assert m["hook"].startswith("Have you ever noticed")
    assert m["shorts_title"].endswith("#shorts") and len(m["shorts_title"]) <= 100
    assert all(h.startswith("#") and " " not in h for h in m["hashtags"])
    assert "#shorts" in m["hashtags"] and len(m["hashtags"]) <= 8
    assert m["source"] == "local"


def test_generate_avoids_duplicate_titles():
    first = social.generate(TEXT, [], "general", False, "P")
    second = social.generate(TEXT, [], "general", False, "P", avoid_titles={first["title"]})
    assert second["title"] != first["title"]


def test_no_speech_clip_gets_tag_based_title():
    m = social.generate("", ["clutch"], "gaming", True, "Stream")
    assert m["title"].startswith("Clutch play")


def test_secrets_are_masked_and_never_overwritten_by_mask():
    settings_store.save({"ai": {"provider": "anthropic", "anthropic_api_key": "sk-ant-secret-1234"}})
    pub = settings_store.public_settings()
    assert pub["ai"]["anthropic_api_key"] == "••••1234"
    assert pub["ai"]["anthropic_api_key_set"] is True
    assert "secret" not in json.dumps(pub)
    # the UI sends the masked value (and *_set flags) back: the real key must survive
    settings_store.save({"ai": pub["ai"]})
    assert settings_store.load()["ai"]["anthropic_api_key"] == "sk-ant-secret-1234"
    assert "anthropic_api_key_set" not in settings_store.load()["ai"]
    settings_store.clear_secret("ai", "anthropic_api_key")
    assert settings_store.load()["ai"]["anthropic_api_key"] == ""
