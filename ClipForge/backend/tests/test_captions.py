import re

import pytest

from app.pipeline import captions, reframe

FRAMES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}


def test_layout_pages_are_relative_ordered_and_bounded(words_sample):
    style = captions.normalize({"preset": "bold_highlight"})
    pages = captions.layout(words_sample, 0.5, 12.0, style)
    assert pages, "expected caption pages"
    prev_end = 0.0
    for p in pages:
        assert p["start"] >= prev_end - 1e-6 and p["end"] > p["start"]
        prev_end = p["end"]
        assert 1 <= len(p["lines"]) <= style["max_lines"]
        for line in p["lines"]:
            text = " ".join(w["w"] for w in line)
            assert len(text) <= style["max_chars"] or len(line) == 1
    # times are relative to the clip start (first word at 1.0 s, clip starts at 0.5 s)
    assert abs(pages[0]["lines"][0][0]["s"] - 0.5) < 1e-6


def test_uppercase_style_uppercases_words(words_sample):
    style = captions.normalize({"preset": "gaming"})
    pages = captions.layout(words_sample, 0.0, 12.0, style)
    assert all(w["w"] == w["w"].upper() for p in pages for ln in p["lines"] for w in ln)


@pytest.mark.parametrize("preset", [p for p in captions.PRESETS if p != "custom"])
@pytest.mark.parametrize("aspect", list(FRAMES))
def test_fit_to_frame_keeps_caption_block_in_safe_area(preset, aspect):
    W, H = FRAMES[aspect]
    for y in (5, 50, 95):  # even extreme user positions get clamped
        s = captions.fit_to_frame(captions.normalize({"preset": preset, "position_y": y}), W, H)
        safe = reframe.SAFE_AREAS[aspect]
        ref = min(W, H) / 1080
        half = s["max_lines"] * s["font_size"] * 1.22 * ref / H / 2
        top = s["position_y"] / 100 - half
        bottom = s["position_y"] / 100 + half
        assert top >= safe["top"] - 0.005, (preset, aspect, y, top)
        assert bottom <= 1 - safe["bottom"] + 0.005, (preset, aspect, y, bottom)
        # the longest allowed line fits between the horizontal safe margins
        margin = max(safe["left"], safe["right"])
        assert s["max_chars"] * captions.char_width(s) * ref <= W * (1 - 2 * margin) + 1


def test_fit_to_frame_respects_safe_area_off():
    s = captions.fit_to_frame(captions.normalize({"preset": "minimal", "position_y": 95, "safe_area": False}), 1080, 1920)
    assert s["position_y"] == 95


def test_to_ass_has_events_and_scales_by_short_side(words_sample):
    style = captions.normalize({"preset": "bold_highlight"})
    pages = captions.layout(words_sample, 0.0, 12.0, style)
    v = captions.to_ass(pages, style, 1080, 1920)
    land = captions.to_ass(pages, style, 1920, 1080)
    assert "PlayResX: 1080" in v and "PlayResY: 1920" in v
    assert v.count("Dialogue:") >= len(words_sample)  # highlight animation = one event per word
    fs_v = int(re.search(r"Style: Cap,[^,]+,(\d+),", v).group(1))
    fs_l = int(re.search(r"Style: Cap,[^,]+,(\d+),", land).group(1))
    assert fs_v == fs_l == style["font_size"]  # both frames have a 1080 px short side


def test_to_ass_watermark_and_escaping():
    style = captions.normalize({"preset": "clean_white"})
    pages = [{"start": 0.0, "end": 1.0, "lines": [[{"s": 0.0, "e": 0.5, "w": "{bad}"}]]}]
    ass = captions.to_ass(pages, style, 1080, 1920, {"text": "@me", "position": "top-left"})
    assert "{bad}" not in ass and "(bad)" in ass
    assert "Style: Mark" in ass and ass.rstrip().endswith("@me")


def test_apply_text_edits_keeps_timing_when_word_count_matches(words_sample):
    seg = {"start": words_sample[0]["s"], "end": words_sample[3]["e"],
           "text": "HERE'S THE THING nobody"}
    out = captions.apply_text_edits(words_sample, [seg])
    assert [w["w"].strip() for w in out] == seg["text"].split()
    assert [w["s"] for w in out] == [w["s"] for w in words_sample[:4]]


def test_apply_text_edits_redistributes_when_word_count_changes(words_sample):
    seg = {"start": 1.0, "end": 3.0, "text": "completely different words here now please"}
    out = captions.apply_text_edits(words_sample, [seg])
    assert len(out) == 6
    assert out[0]["s"] == 1.0 and out[-1]["e"] <= 3.0
    assert all(a["e"] <= b["s"] + 1e-6 for a, b in zip(out, out[1:]))


def test_segments_from_words_round_trip(words_sample):
    segs = captions.segments_from_words(words_sample)
    assert len(segs) == 2 and segs[0]["text"].endswith("money.")
