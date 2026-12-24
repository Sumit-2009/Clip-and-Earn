import numpy as np

from app.pipeline import moments
from app.pipeline.audio_analysis import HOP

SENTENCES = [
    "Welcome back to the show everyone.",
    "Here's the thing nobody tells you about starting a business.",
    "The first year is not about making money at all.",
    "I remember one time a customer walked in and told me he sold his company.",
    "I was like, what? He was wearing flip flops!",
    "That moment changed how I think about success.",
    "Honestly, I think the biggest mistake is trying to look rich.",
    "Save ten percent of every paycheck and invest it.",
    "Have you ever noticed that successful people have boring routines?",
    "They wake up at the same time every single day.",
    "Discipline is not exciting, but it works.",
    "Thanks for watching, see you next week.",
]


def make_transcript():
    words, t = [], 0.5
    for s in SENTENCES:
        for tok in s.split():
            words.append({"s": round(t, 2), "e": round(t + 0.28, 2), "w": " " + tok, "p": 0.93})
            t += 0.36
        t += 0.8  # pause between sentences
    return {"segments": [{"start": 0, "end": t, "text": " ".join(SENTENCES), "words": words}]}, t


def make_audio(duration, loud=None):
    n = int(duration / HOP) + 1
    rms = np.full(n, -20.0, np.float32)
    excite = np.zeros(n, np.float32)
    if loud:
        a, b = int(loud[0] / HOP), int(loud[1] / HOP)
        rms[a:b] = -8
        excite[a:b] = 4.0
    return {"rms_db": rms, "peak": np.full(n, 0.3, np.float32), "silent": np.zeros(n, bool), "excite": excite,
            "floor_db": -60.0, "silence_db": -40.0}


PREFS = {"min_duration": 8, "max_duration": 25, "target_duration": 15, "style": "podcast", "clip_count": 3}


def test_clips_start_and_end_on_sentence_boundaries():
    tr, dur = make_transcript()
    eng, cands, picked = moments.run(tr, make_audio(dur), None, {}, PREFS, dur)
    assert cands and picked
    starts = [s.start for s in eng.sents]
    ends = [s.end for s in eng.sents]
    for c in picked:
        assert min(abs(c.start - s) for s in starts) < 0.5, "clip must start at a sentence start"
        assert min(abs(c.end - e) for e in ends) < 0.6, "clip must end at a sentence end"


def test_selection_respects_count_duration_and_no_overlap():
    tr, dur = make_transcript()
    _, _, picked = moments.run(tr, make_audio(dur), None, {}, PREFS, dur)
    assert 1 <= len(picked) <= PREFS["clip_count"]
    for c in picked:
        assert PREFS["min_duration"] - 0.5 <= c.end - c.start <= PREFS["max_duration"] + 3.5
        assert 0 <= c.score <= 100
        assert set(moments.DIMS) <= set(c.dims)
    spans = sorted((c.start, c.end) for c in picked)
    for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
        overlap = max(0.0, min(a1, b1) - max(a0, b0))
        assert overlap <= 0.15 * min(a1 - a0, b1 - b0) + 1e-6


def test_reasons_cite_evidence():
    tr, dur = make_transcript()
    eng, _, picked = moments.run(tr, make_audio(dur), None, {}, PREFS, dur)
    for c in picked:
        r = eng.reason(c)
        assert r and r.endswith(".") and len(r) > 15


def test_intro_outro_is_penalised():
    tr, dur = make_transcript()
    eng, cands, _ = moments.run(tr, make_audio(dur), None, {}, {**PREFS, "clip_count": 50}, dur)
    meta = [c.score for c in cands if c.raw.get("meta")]
    clean = [c.score for c in cands if not c.raw.get("meta")]
    assert meta and clean and max(meta) < max(clean)


def test_gaming_mode_finds_loud_reaction():
    tr, dur = make_transcript()
    loud = (30.0, 34.0)
    prefs = {**PREFS, "style": "gaming", "gaming_mode": True}
    eng, cands, picked = moments.run(tr, make_audio(dur, loud), None, {}, prefs, dur)
    assert eng.peaks(), "the loud section must be detected as an energy peak"
    assert any(c.origin == "reaction" for c in cands)
    assert any(c.start <= 32 <= c.end for c in picked), "the reaction should be in a picked clip"


def test_target_count_scales_with_density():
    assert moments.target_count({"density": "low"}, 3600) < moments.target_count({"density": "high"}, 3600)
    assert moments.target_count({"clip_count": 7}, 3600) == 7
    assert moments.target_count({"density": "normal"}, 60) == 3  # floor
