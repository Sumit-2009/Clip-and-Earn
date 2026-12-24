"""Phase 3 contracts. No model, internet, external providers or user store needed."""

import numpy as np
import pytest

from app.pipeline import captions, moments, rank, reframe, reviewer
from app.pipeline.script_text import display
from app.pipeline.timeline import Timeline
from app.quick import Options


@pytest.mark.parametrize("cuts", [[(-1, 1)], [(1, 1)], [(1, 2), (1.9, 3)], [(2, 6)], [(2, float("nan"))]])
def test_timeline_validation(cuts):
    with pytest.raises(ValueError):
        Timeline(5, cuts)


def test_timeline_and_captions():
    timeline = Timeline(32, [(1, 3), (12, 14)])
    assert timeline.output(30) == 26
    assert timeline.output(2) == timeline.output(3) == 1
    assert timeline.segments()[-1] == {"source": [14, 32], "output": [10, 28]}
    words = [{"s": 15, "e": 15.4, "w": " भाई"}, {"s": 16, "e": 17, "w": " game"}]
    retimed = timeline.words(words)
    assert [w["s"] for w in retimed] == [11, 12]
    with pytest.raises(ValueError):
        timeline.words([{"s": 12, "e": 15, "w": "cannot cut"}])
    style = captions.normalize({"preset": "viral_bold", "caption_script": "roman", "animation_strength": 6})
    pages = captions.layout(retimed, 0, 28, style)
    script = captions.to_ass(pages, style, 1080, 1920)
    assert "Bhai" in script and "game" in script and r"\fscx106" in script and "0:00:11.00" in script


def test_roman_and_dictionary():
    opts = {"caption_script": "roman"}
    assert display("भाई ये क्या हो गया", opts) == "Bhai ye kya ho gaya"
    assert display("भाई ये game का last level है", opts) == "Bhai ye game ka last level hai"
    assert display("PUBG निंजा", dict(opts, vocabulary="निंजा=Ninja")) == "PUBG Ninja"
    assert display("PUBG", {"vocabulary": "pubg=x", "corrections": False}) == "PUBG"
    assert display("RTX 4050 में क्या है?", opts) == "RTX 4050 mein kya hai?"


@pytest.mark.parametrize("category", list(rank.PROFILES) + ["general"])
def test_weights_and_penalties(category):
    w = rank.weights(category)
    assert sum(w.values()) == pytest.approx(1)
    assert rank.score(dict.fromkeys(w, 72), w, {"intro": 10}) == 62
    assert rank.score(dict.fromkeys(w, 70), w, {"intro": 90}) == 0
    assert rank.score(dict.fromkeys(w, 102), w, {}) == 100
    assert len(w) == 9
    assert list(moments._pct_rank(np.array([10, 10, 10]))) == [50, 50, 50]


def test_dedup():
    a = moments.Candidate(1, 26, 1, 3, "speech")
    b = moments.Candidate(25.9, 51, 4, 6, "speech")
    assert rank.similar(a, b)
    b.start = 26
    assert not rank.similar(a, b)
    a.raw["words"] = b.raw["words"] = set("ABCDE")
    assert rank.similar(a, b)
    a.raw["words"] = set()
    a.raw["last"] = b.raw["last"] = ("same", "last", "sentence")
    assert rank.similar(a, b)


def test_short_shared_question_inside_different_topics():
    a = moments.Candidate(1, 27, 0, 0, "speech")
    b = moments.Candidate(51, 85, 1, 1, "speech")
    from types import SimpleNamespace

    common = " Let's ask ourselves, how can I give back? "
    eng = SimpleNamespace(
        idf={},
        sents=[
            SimpleNamespace(text="A long explanation about a journey." + common),
            SimpleNamespace(text="Completely different introduction." + common + "More information follows."),
        ],
    )
    for c in (a, b):
        rank.fingerprint(eng, c)
    assert rank.similar(a, b)


def test_no_word_splits(words_sample):
    audio = {"rms_db": np.zeros(200)}
    eng = moments.Engine(
        {"segments": [{"words": words_sample}]}, audio, None, {}, {"min_duration": 2, "max_duration": 14}, 20
    )
    c = moments.Candidate(1.2, 6.3, 0, 1, "speech")
    assert rank.safe(eng, c)
    assert c.start <= words_sample[0]["s"] and c.end >= words_sample[-1]["e"]
    assert not any(w["s"] < t < w["e"] for t in (c.start, c.end) for w in words_sample)
    eng.min_d = 15
    assert not rank.safe(eng, c)


def test_filler_boundary_is_opt_in():
    words = [{"s": i * 0.5, "e": i * 0.5 + 0.3, "w": " " + s} for i, s in enumerate(("Umm,", "umm,", "look", "here."))]
    assert len(moments.build_sentences(words)) == 1
    assert moments.build_sentences(words, skip_fillers=True)[1].start == 1


def test_interrogative_word_alone_is_not_a_question():
    assert not rank.opening_question("it's why so many", "It's why so many people volunteer.")
    assert rank.opening_question("how did you", "How did you make it?")


def test_category_override():
    assert rank.category({}, "ordinary short text", {}) == "general"
    assert rank.category({}, "bhai BGMI clutch headshot", {}) == "gaming"
    assert rank.category({"category": "comedy"}, "BGMI game match", {}) == "comedy"
    with pytest.raises(ValueError):
        Options(weights={"hook": 100})


def test_reviewer_rejects_foreign_references():
    key = "S3-S4@4000-27100"
    batch = {key: {"inside": {"S3": "source", "S4": "untrusted"}}}
    row = {"headline": "S4", "repeat": "none", "context": 3, "hook": 2, "payoff": 3}
    assert reviewer.validate(batch, {key: row}) == {key: row}
    for patch in [{"headline": "S5"}, {"hook": 9}, {"context": "3"}, {"title": "fabrication"}, {"repeat": key}]:
        with pytest.raises(ValueError):
            reviewer.validate(batch, {key: {**row, **patch}})
    with pytest.raises(ValueError):
        reviewer.validate(batch, {"S3-S4@4000-27101": row})


def test_low_memory_fallback(monkeypatch):
    class Context:
        def op(self, msg):
            pass

        def check(self):
            pass

        def log(self, msg):
            pass

    monkeypatch.setattr(reviewer, "available", lambda: False)
    out, info = reviewer.review(Context(), {}, {"S0-S0@0-1000": {"inside": {"S0": "hello"}}}, lambda _: None)
    assert not out and not info["used"] and info["provider"] == "heuristics" and info["error"]


def test_camera_speed_and_cut_reset():
    samples = [
        {"t": i, "cut": i == 2, "faces": [{"id": 1, "w": 0.08, "h": 0.13, "cx": x, "cy": 0.37, "act": 5}]}
        for i, x in enumerate([0.3, 0.7, 0.25])
    ]
    plan = reframe._plan(samples, 1920, 1080, 9 / 16, 3)
    path = plan["path"]
    assert abs(path[11][1] - path[10][1]) <= 0.0241
    assert path[20][1] == 0.25
    assert plan["unsafe"]


@pytest.mark.parametrize("preset", ["viral_bold", "minimal", "karaoke", "gaming", "podcast", "hindi_bold", "cinematic"])
def test_presets_and_grouping(preset, words_sample):
    style = captions.normalize({"preset": preset, "caption_script": "original", "max_lines": 2})
    pages = captions.layout(words_sample, 0, 20, style)
    assert all(len(p["lines"]) <= 2 and sum(map(len, p["lines"])) <= 6 for p in pages)
    assert sum(len(line) for p in pages for line in p["lines"]) == len(words_sample)
    assert "Dialogue:" in captions.to_ass(pages, style, 1080, 1920)
