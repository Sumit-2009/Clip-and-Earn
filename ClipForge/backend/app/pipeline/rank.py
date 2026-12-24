"""Quick Clip ranking. All timestamps are source seconds until the renderer retimes them."""

import bisect
import hashlib
import json
import math
import re
from collections import Counter

import numpy as np

from . import moments, reviewer
from .audio_analysis import HOP
from .script_text import display

WEIGHTS = {
    "hook": 20,
    "entertainment": 15,
    "context": 15,
    "curiosity": 10,
    "payoff": 10,
    "visual": 10,
    "clarity": 5,
    "standalone": 10,
    "ending": 5,
}
PROFILES = {
    "gaming": {"entertainment": 1.5, "visual": 1.7, "payoff": 1.3},
    "interview": {"context": 1.6, "ending": 1.6, "clarity": 1.5},
    "podcast": {"context": 1.4, "curiosity": 1.4, "standalone": 1.4},
    "comedy": {"entertainment": 1.4, "payoff": 1.8, "ending": 1.3},
    "reaction": {"entertainment": 1.6, "visual": 1.4},
    "educational": {"standalone": 1.6, "payoff": 1.5, "clarity": 1.5},
    "vlog": {"visual": 1.5, "curiosity": 1.3},
    "motivation": {"hook": 1.25, "entertainment": 1.35, "context": 1.3},
    "storytelling": {"context": 1.4, "payoff": 1.8, "ending": 1.6},
}
CUES = {
    "gaming": "game gameplay lobby bgmi kill kills squad clutch respawn headshot valorant minecraft noob knockout match गेम किल मैच",
    "interview": "interview guest interviewer asked साक्षात्कार सवाल",
    "podcast": "podcast discussion episode disagree debate opinion पॉडकास्ट बहस",
    "comedy": "joke funny haha laugh comedy मजाक हंसी चुटकुला",
    "reaction": "reaction reacts shocked shocking omg crazy यार अरे",
    "vlog": "vlog trip travel tour journey सफर घूमने",
    "educational": "lesson explain step example tutorial learn solution samjho उदाहरण सीखो समझो",
    "motivation": "believe discipline success dreams motivation मेहनत सपने सफलता",
    "storytelling": "story once suddenly finally kahani achanak कहानी अचानक आखिर",
}
QUESTION = r"(?:^|\s)(?:why|how|what|who|kya|kaise|kyun|kahan|क्या|कैसे|क्यों|कौन)(?:\s|$)|\?"
SURPRISE = (
    r"(?:^|\s)(?:lekin|achanak|unexpected|suddenly|actually|लेकिन|अचानक|पता चला|फिर भी|परंतु|shock|plot twist)(?:\s|$)"
)
REACTION = r"(?:^|\s)(?:omg|wow|arre|arey|haha+|lol|clutch|jeet|haar|अरे|वाह|हाहा|जीत|हार|बच गया)(?:\s|$)|!"
BAD_START = r"^(?:uh+|umm*|matlab|मतलब|और फिर|वही|उसने|as i said|like i said|as mentioned|toh phir|because|which|and then)(?:[ ,]|$)"
PITCH = r"sponsored by|use (?:my |our )?(?:discount |promo )?code|paid partnership|आज के स्पॉन्सर"
OUTRO = r"thanks for watching|like and subscribe|see you (?:guys )?next|चैनल को सब्सक्राइब"


def tokens(text):
    return moments.RX_TOKEN.findall(text.lower())


def category(opts, text, faces):
    if opts.get("category", "auto") != "auto":
        return opts["category"]
    freq = Counter(tokens(text))
    scores = {k: sum(min(3, freq[x]) for x in v.split()) for k, v in CUES.items()}
    scores["gaming"] += 2 * bool(faces.get("facecam"))
    scores["interview"] += min(3, text.count("?") // 2) * any(n > 1 for _, n, _ in faces.get("timeline", []))
    first, second = sorted(scores, key=scores.get, reverse=True)[:2]
    return first if scores[first] >= 3 and scores[first] >= scores[second] * 1.25 else "general"


def weights(style, base=None):
    values = {k: v * PROFILES.get(style, {}).get(k, 1) for k, v in (base or WEIGHTS).items()}
    return {k: v / sum(values.values()) for k, v in values.items()}


def score(dims, profile, penalties):
    return round(max(0, min(100, sum(profile[k] * float(v) for k, v in dims.items()) - sum(penalties.values()))), 1)


def safe(eng, c):
    if c.i <= c.j:
        first, last = eng.sents[c.i], eng.sents[c.j]
        # A fresh introduction after dead air belongs to a separate sequence.
        for s in eng.sents[c.i + 1 : c.j + 1]:
            if s.gap_before >= 2 and re.match(r"(?:hi[, ]|hello |welcome (?:to|back)|नमस्कार|नमस्ते)", s.text.lower()):
                return False
            if s.gap_before >= 5 and not eng.gaming:
                gap_cuts = np.searchsorted(eng.cuts, s.start) - np.searchsorted(eng.cuts, s.start - s.gap_before)
                if gap_cuts or s.gap_before > 9:
                    return False
        a = eng.words[first.w0 - 1]["e"] if first.w0 else 0
        b = eng.words[last.w1]["s"] if last.w1 < len(eng.words) else eng.duration
        if a > first.start or b < last.end - 0.001:
            return False
        # Cut only in the unspoken gap. Use shared midpoints to keep adjacent clips disjoint.
        left = max((first.start + a) / 2, first.start - 0.27)
        right = min((last.end + b) / 2, last.end + 0.46)

        def boundary(lo, hi):
            cuts = eng.cuts[np.searchsorted(eng.cuts, lo) : np.searchsorted(eng.cuts, hi, side="right")]
            return float(cuts[0]) if len(cuts) else min(hi, max(lo, eng._quiet_point(lo, hi)))

        c.start = boundary(left, max(left, first.start - 0.09))
        c.end = boundary(min(right, last.end + 0.13), right)
        if c.end - c.start < eng.min_d:
            c.start, c.end = left, right
    c.start, c.end = round(max(0, c.start), 3), round(min(c.end, eng.duration), 3)
    if not eng.min_d - 0.0001 <= c.end - c.start <= eng.max_d + 0.0001:
        return False
    for t in (c.start, c.end):
        idx = bisect.bisect_left(eng.word_starts, t)
        if any(w["e"] > t for w in eng.words[max(0, idx - 10) : idx]):
            return False
    return not c.peak or c.start + 0.8 < c.peak < c.end - 0.65


def opening_question(opening, sentence):
    # "It's why..." and "I know what..." are assertions. Only award the
    # question bonus when the transcript also supplies question punctuation.
    return "?" in opening or ("?" in sentence and bool(re.search(QUESTION, opening)))


def features(eng, c, profile):
    a, b = c.start, c.end
    group = eng.sents[c.i : c.j + 1]
    ws = eng.words[group[0].w0 : group[-1].w1] if group else []
    text = " ".join(s.text.lower() for s in group)
    opening = "".join(w["w"] for w in ws if w["s"] < a + 3).lower().strip()
    ending = group[-1].text.lower() if group else ""
    nxt = eng.sents[c.j + 1] if c.j + 1 < len(eng.sents) else None
    prev = eng.sents[c.i - 1] if c.i else None
    cue = opening_question(opening, group[0].text if group else "")
    intro_motion = eng._motion(a, a + 3)
    immediate = bool(intro_motion is not None and np.max(intro_motion) > max(3 * eng.motion_med, 6))
    energy = eng._audio("excite", a, b)
    # Several short, closely spaced bursts are a weak laughter proxy only.
    pulses = np.flatnonzero(np.diff((energy > 2.7).astype(np.int8)) == 1)
    rhythm = bool(len(pulses) >= 3 and np.any(pulses[2:] - pulses[:-2] <= 12))
    reveal = bool(re.search(SURPRISE, text))
    react = bool(re.search(REACTION, text))
    qna = any("?" in s.text for s in group[:-1]) and not ending.endswith("?")
    laughing = bool(re.search(r"ha ha|haha|हाहा|हंसी|laugh", text))
    db = eng._audio("rms_db", a, b)
    burst = float(np.max(energy, initial=0))
    peak = round(int(a / HOP) * HOP + int(np.argmax(energy)) * HOP, 3) if len(energy) else a
    jump = float(np.max(np.diff(db), initial=0))
    mod = float(np.percentile(db, 85) - np.percentile(db, 10)) if len(db) else 0
    speed = [(s.w1 - s.w0) / max(1, s.end - s.start) for s in group]
    pace = bool(len(speed) > 1 and max(speed) - min(speed) > 1.3)
    mot = eng._motion(a, b)
    activity = min(1, float(np.percentile(mot, 90)) / eng.motion_med / 3) if mot is not None else 0
    cuts = int(np.searchsorted(eng.cuts, b) - np.searchsorted(eng.cuts, a))
    vis = [(n, m) for t, n, m in eng.faces.get("timeline", []) if a <= t < b]
    face = sum(n > 0 for n, _ in vis) / max(1, len(vis))
    moved = any(0.025 < m < 0.3 for _, m in vis)
    near_peak = any(abs(t - peak) < 1.5 and 0.05 < m < 0.25 and n == 1 for t, n, m in eng.faces.get("timeline", []))
    prob = float(np.mean([w.get("p", 0.8) for w in ws])) if ws else 0
    silence = c.raw["silence"]
    evidence = []
    for flag, why in [
        (cue, "question in the opening"),
        (immediate, "movement in the first three seconds"),
        (qna, "question followed by more dialogue"),
        (reveal, "contrast or reveal language"),
        (laughing, "laughter cue in transcript"),
        (rhythm and (react or laughing), "clustered audio bursts"),
        (react, "expressive wording"),
        (pace, "change of speech pace"),
        (burst > 3 and jump > 8, "sharp rise in voice or sound level"),
        (activity > 0.7, "increased on-screen motion"),
        (cuts, "scene transition"),
        (moved, "visible subject movement"),
        (face > 0.6, "faces visible in most samples"),
        (ending.endswith((".", "!", "।")), "sentence ends cleanly"),
        (prob > 0.85, "high transcription confidence"),
    ]:
        if flag:
            evidence.append(why)
    d = c.dims
    action = activity > 0.7 and burst > 2 and (cuts or moved or eng.gaming)
    dims = {
        "hook": 0.65 * d["hook"]
        + 10 * immediate
        + 18 * bool(opening)
        + 22 * cue
        + 14 * bool(re.search(SURPRISE + "|" + REACTION, opening)),
        "entertainment": 0.6 * d["emotion"]
        + 0.2 * d["info"]
        + 10 * pace
        + 13 * react
        + 9 * bool(action)
        + 10 * laughing
        + 4 * (rhythm and (react or laughing)),
        "context": 0.75 * d["context"] + 20 * bool(group) + 10 * qna,
        "curiosity": 0.37 * d["engagement"] + 0.4 * d["info"] + 18 * cue + 16 * reveal + 10 * bool(action),
        "payoff": 0.55 * d["story"]
        + 0.22 * d["info"]
        + 16 * qna
        + 15 * reveal
        + 14 * bool(re.search(REACTION, ending))
        + 10 * bool(ending),
        "visual": 0.5 * d["visual"] + 26 * activity + 15 * face + 8 * bool(cuts) + 5 * moved,
        "clarity": 0.55 * d["clarity"] + 30 * prob + 15 * min(1, mod / 15),
        "standalone": d["standalone"],
        "ending": d["ending"],
    }
    if not group and action and eng.gaming:
        dims.update(hook=65, context=65, entertainment=79, payoff=70, curiosity=65, visual=85)
    dims = {k: round(float(np.clip(v, 0, 100)), 1) for k, v in dims.items()}
    penalties = {}
    problems = [
        (silence > 0.31 and not action, "silence", min(35, round(55 * (silence - 0.26)))),
        (dims["hook"] < 31, "weak opening", 5),
        (re.search(BAD_START, opening), "dependent opening", 7),
        (prev and prev.text.endswith("?") and prev.gap_after < 1.2, "missing question", 11),
        (prev and re.match(r"^(wow|arre|वाह|अरे|haha|omg)\b", opening), "isolated reaction", 9),
        (ending.endswith("?") and nxt, "unanswered question", 15),
        (nxt and nxt.gap_before < 1.15 and re.search(REACTION, nxt.text.lower()[:35]), "reaction after cut", 9),
        (group and not ending.endswith((".", "!", "?", "।", "॥")) and group[-1].gap_after < 0.5, "abrupt ending", 9),
        (re.match(r"(hi\b|hello\b|hey guys|welcome back|नमस्कार दोस्तों|हेलो दोस्तों)", opening), "greeting", 12),
        (
            re.match(r"^(especially|it's why|that's why|and that's|so that's|जिससे|इसलिए)\s", opening),
            "dependent clause",
            8,
        ),
        (re.search(PITCH, text), "sponsor read", 35),
        (re.search(OUTRO, text), "outro", 18),
        (len(group) > len({s.text.lower() for s in group}), "repeated dialogue", 10),
        (mod < 6 and eng.audio["floor_db"] > -31, "possible background noise", 7),
        (ws and prob < 0.58, "uncertain transcript", 10),
    ]
    for problem, name, value in problems:
        if problem:
            penalties[name] = value
    if not evidence:
        evidence.append(f"{len(group)} transcript segments in this window")
    c.peak = peak if a < peak < b else None
    ref = f"S{c.i}-S{c.j}@{round(a * 1000)}-{round(b * 1000)}"
    c.raw["details"] = {
        "ref": ref,
        "category": eng.style,
        "signals": dims,
        "penalties": penalties,
        "weights": {k: round(v, 5) for k, v in profile.items()},
        "evidence": evidence,
        "confidence": "high" if prob > 0.84 and vis else "medium" if prob > 0.6 else "limited",
        "reaction_time": peak
        if burst > 2.5
        and (near_peak or any(abs(s.end - peak) < 1.4 and re.search(REACTION, s.text.lower()) for s in group))
        and a + 1.2 < peak < b - 1.2
        else None,
        "audio_jump_db": round(jump, 1),
        "motion": round(activity, 2),
        "face_fraction": round(face, 2),
    }
    c.score = score(dims, profile, penalties)


def fingerprint(eng, c):
    # Compare overlapping phrases as well as whole-window topics. A repeated payoff
    # can occupy only a small fraction of the longer of the two clips.
    sequence = [t for s in eng.sents[c.i : c.j + 1] for t in tokens(s.text)]
    words = {t for t in sequence if len(t) > 2 and t not in moments.L.STOPWORDS}
    rare = sorted(words, key=lambda t: (-eng.idf.get(t, 0), t))[:10]
    phrases = {hash(tuple(sequence[i : i + 5])) for i in range(len(sequence) - 4)}
    last = tokens(eng.sents[c.j].text) if c.j >= c.i else []
    c.raw.update(words=words, topics=set(rare), phrases=phrases, last=tuple(last[-9:]) if len(last) >= 5 else None)
    if c.peak and len(words) < 6 and c.start + 2.5 < c.peak < c.end - 2.5:
        # A peak alone is insufficient. Compare five seconds of the surrounding envelope.
        pos = round(c.peak / HOP)
        curve = eng.audio["rms_db"][pos - 25 : pos + 25]
        if len(curve) == 50 and np.std(curve) > 4:
            vector = curve - np.mean(curve)
            c.raw["envelope"] = vector / np.linalg.norm(vector)


def similar(a, b):
    if min(a.end, b.end) > max(a.start, b.start):
        return True
    if a.peak and b.peak and abs(a.peak - b.peak) < 2:
        return True
    if a.raw.get("last") and a.raw["last"] == b.raw.get("last"):
        return True
    if len(a.raw.get("phrases", set()) & b.raw.get("phrases", set())) >= 3:
        return True
    if "envelope" in a.raw and "envelope" in b.raw:
        if float(np.dot(a.raw["envelope"], b.raw["envelope"])) > 0.93:
            return True
    for key, limit in (("words", 0.68), ("topics", 0.74)):
        x, y = a.raw.get(key, set()), b.raw.get(key, set())
        if min(len(x), len(y)) >= 4 and len(x & y) / math.sqrt(len(x) * len(y)) >= limit:
            return True
    return False


def choose(ctx, eng, cands, count, exclude, avoid, pdir, opts, progress):
    profile = weights(eng.style, opts.get("weights"))
    eligible = []
    for i, c in enumerate(cands):
        if i % 100 == 0:
            ctx.check()
        features(eng, c, profile)
        if c.score >= 46 and not any(a < c.end and b > c.start for a, b in exclude):
            eligible.append(c)
    # Top candidates across the timeline, before the more expensive semantic pass.
    ordered = sorted(eligible, key=lambda c: -c.score)
    limit = {"fast": 4, "balanced": 8, "quality": 15}[opts.get("profile", "balanced")]
    short = []
    # Give later portions an opportunity even if a chatty opening produced
    # many variants. Allocate one place per occupied time band, then fill by rank.
    bands = {}
    for c in ordered:
        if c.i <= c.j:
            bands.setdefault(int(c.start * limit / max(1, eng.duration)), c)
    for c in [*bands.values(), *ordered]:
        if c.j < c.i or any(
            min(c.end, x.end) - max(c.start, x.start) > 0.45 * min(x.end - x.start, c.end - c.start) for x in short
        ):
            continue
        fingerprint(eng, c)
        if any((x.end <= c.start or x.start >= c.end) and similar(x, c) for x in short):
            continue
        short.append(c)
        if len(short) >= limit:
            break
    items = {}
    for c in short:
        items[c.raw["details"]["ref"]] = {
            "before": eng.sents[c.i - 1].text[-125:] if c.i else "",
            "inside": {f"S{k}": eng.sents[k].text[:450] for k in range(c.i, c.j + 1)},
            "after": eng.sents[c.j + 1].text[:125] if c.j + 1 < len(eng.sents) else "",
        }
    key = hashlib.sha256(
        json.dumps([items, opts.get("local_model"), opts.get("intelligence"), reviewer.MODEL.stat().st_mtime_ns if reviewer.MODEL.is_file() else 0, reviewer.SYSTEM], sort_keys=True).encode()
    ).hexdigest()
    cache = pdir / "reviews.json"
    result = None
    if cache.exists() and opts.get("intelligence", "auto") == "auto" and opts.get("local_model", "qwen3") == "qwen3":
        try:
            saved = json.loads(cache.read_text())
            if key == saved["key"]:
                result = reviewer.validate(items, saved["result"]), dict(saved["info"], cached=True)
                ctx.log("Reusing verified local AI review")
        except (KeyError, ValueError, OSError):
            pass
    if result is None:
        result = reviewer.review(ctx, opts, items, progress)
        if result[1].get("provider") == "qwen3" and not result[1].get("error"):
            cache.write_text(json.dumps({"key": key, "result": result[0], "info": result[1]}))
    reviews, info = result
    by_ref = {c.raw["details"]["ref"]: c for c in short}
    for ref, r in reviews.items():
        c = by_ref[ref]
        detail = c.raw["details"]
        detail["review"] = r
        for signal in ("context", "hook", "payoff"):
            detail["signals"][signal] = round(0.68 * detail["signals"][signal] + 8 * r[signal], 1)
        c.score = score(detail["signals"], profile, detail["penalties"])
    for ref, r in reviews.items():
        if r["repeat"] != "none":
            a, b = by_ref[ref], by_ref[r["repeat"]]

            # The small model sometimes labels a whole discussion as one event.
            # Require evidence of shared content before suppressing other time ranges.
            def content(c):
                return {
                    t
                    for s in eng.sents[c.i : c.j + 1]
                    for t in tokens(s.text)
                    if len(t) > 3 and t not in moments.L.STOPWORDS
                }

            first, second = content(a), content(b)
            if len(first & second) >= max(2, 0.23 * min(len(first), len(second))):
                min([a, b], key=lambda x: x.score).raw["repeat"] = True
    ctx.op("Local signals · checking overlap, topics and endings")
    with (pdir / "candidates.jsonl").open("w", encoding="utf8") as audit:
        for c in cands:
            audit.write(
                json.dumps(
                    dict(
                        start=c.start,
                        end=c.end,
                        score=c.score,
                        **c.raw["details"],
                        transcript=" ".join(s.text for s in eng.sents[c.i : c.j + 1]),
                    ),
                    ensure_ascii=False,
                )
                + "\n"
            )
    picked = []
    for c in ordered:
        if c.score >= 60 and "phrases" not in c.raw:
            fingerprint(eng, c)
    repeats = [c for c in short if c.raw.get("repeat")]
    possible = [
        c
        for c in ordered
        if c.score >= 60
        and not any(
            min(c.end, x.end) - max(c.start, x.start) > 0.6 * min(x.end - x.start, c.end - c.start) for x in repeats
        )
    ]
    for _ in range(count):
        if not possible:
            break

        def utility(c):
            separation = min([abs((x.start + x.end - c.start - c.end) / 2) for x in picked], default=eng.duration)
            return (
                c.score
                + min(3, 10 * separation / max(1, eng.duration))
                - 12 * any(a < c.end and b > c.start for a, b in avoid)
            )

        best = max(possible, key=utility)
        # Resolve conflicts by quality, before applying a diversity bonus to distinct events.
        best = max((x for x in possible if similar(x, best)), key=lambda x: x.score)
        picked.append(best)
        possible = [x for x in possible if not similar(x, best)]
    if picked:
        # Quality bands are internal, never a view forecast.
        for c in picked:
            c.raw["details"]["label"] = next(
                label
                for minimum, label in [(90, "Exceptional"), (80, "Strong"), (70, "Good"), (60, "Moderate"), (0, "Weak")]
                if c.score >= minimum
            )
    return picked, info


def run(ctx, tr, a, visual, faces, prefs, duration, title):
    style = category(prefs["quick"], title + " " + " ".join(s["text"] for s in tr["segments"]), faces)
    eng = moments.Engine(tr, a, visual, faces, dict(prefs, style=style, gaming_mode=style == "gaming"), duration)
    unique = {}
    for start in range(0, math.ceil(duration), 180):
        ctx.check()
        # Each chunk owns starts, but may read up to max_duration past its right edge.
        lo, hi = [bisect.bisect_left(eng.sent_starts, t) for t in (start, start + 180)]
        for c in eng.candidates(lo, hi, peaks=False):
            if safe(eng, c):
                unique[(c.start, c.end)] = c
    for c in eng._peak_candidates():
        if safe(eng, c):
            unique.setdefault((c.start, c.end), c)
    cands = list(unique.values())
    try:
        eng.score(cands)
    except (ArithmeticError, IndexError, ValueError) as exc:
        ctx.log(f"Base feature extraction unavailable ({type(exc).__name__}). Using timing and audiovisual evidence.")
        for c in cands:
            span = eng.sents[c.i : c.j + 1]
            last = span[-1].text if span else ""
            quiet = eng._audio("silent", c.start, c.end)
            silence = float(np.mean(quiet)) if len(quiet) else 1
            c.raw = {"silence": silence}
            c.dims = dict.fromkeys(moments.DIMS, 0.0)
            c.dims.update(
                hook=70 if span and "?" in span[0].text else 40,
                context=70 if len(span) >= 2 else 30,
                standalone=70 if span else 20,
                ending=85 if last.endswith((".", "!", "।")) else 35,
                clarity=100 * (1 - silence),
                visual=50 if eng._motion(c.start, c.end) is not None else 0,
            )
    return eng, cands, None


def metadata(eng, c, opts, title):
    detail = c.raw["details"]
    sentences = {f"S{k}": eng.sents[k].text for k in range(c.i, c.j + 1)}
    selected = detail.get("review", {}).get("headline")
    ordered = list(sentences.values())
    headline = sentences.get(selected)
    if not headline or len(headline.split()) < 4 or re.match(BAD_START, headline.lower()):
        substantial = [s for s in ordered if len(s.split()) >= 4]
        headline = next((s for s in substantial if "?" in s), None) or min(
            substantial, key=lambda s: abs(len(s) - 54), default=" ".join(ordered) or title
        )

    def excerpt(t, n=74):
        t = display(" ".join(t.split()), opts)
        return t if len(t) <= n else (t[:n].rsplit(" ", 1)[0] or t[:n]) + "…"

    if len(headline) > 74:
        # Prefer intact source clauses to cutting through a long sentence.
        phrases = [s.strip() for s in re.split(r"[,;:—]", headline) if 4 <= len(s.split()) and len(s) <= 74]
        if phrases:
            headline = max(phrases, key=lambda s: ("?" in s, len(s)))
    primary = excerpt(headline)
    alt = next((excerpt(s) for s in ordered if len(s.split()) >= 4 and excerpt(s) != primary), excerpt(headline, 44))
    desc = excerpt(" ".join(ordered), 245)
    common = Counter(t for t in tokens(desc) if t not in moments.L.STOPWORDS and len(t) > 3 and "'" not in t)
    relevant = sorted(common, key=lambda t: -(1 + math.log(common[t])) * (1 + eng.idf.get(t, 0)))
    tags = ["#" + t for t in relevant[:4]]
    hook = excerpt(headline, 34)
    social = {"title": primary, "category": eng.style, "analysis": detail, "source": "extractive"}
    if opts.get("metadata", True):
        social.update(shorts_title=alt, description=desc, caption=desc, hashtags=tags, hook=hook)
    if opts.get("hook_overlay") and sentences:
        social["overlay"] = hook
    return social, ", ".join(detail["evidence"][:3]).capitalize() + "."
