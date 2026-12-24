"""Local clip-selection engine (works with no AI API at all).

Pipeline:
  words -> sentences -> candidate windows (sentence-aligned + reaction-anchored)
        -> 10 scoring dimensions -> style weighting -> diverse non-overlapping picks

Every candidate's score is an internal ranking indicator built from measured
signals (transcript phrases, loudness relative to the local baseline, silence,
motion, scene cuts). It does not predict virality.
"""
from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass, field

import numpy as np

from . import lexicon as L
from .audio_analysis import HOP

DIMS = ["hook", "context", "emotion", "info", "story", "clarity", "visual", "engagement", "ending", "standalone"]
DIM_LABELS = {
    "hook": "Hook strength", "context": "Context completeness", "emotion": "Emotional engagement",
    "info": "Information value", "story": "Storytelling", "clarity": "Audio clarity", "visual": "Visual quality",
    "engagement": "Audience engagement", "ending": "Ending quality", "standalone": "Standalone clarity",
}
STYLE_WEIGHTS: dict[str, dict[str, float]] = {
    "general":      dict(hook=1.2, context=1.1, emotion=1.0, info=1.0, story=0.9, clarity=0.8, visual=0.5, engagement=1.1, ending=1.0, standalone=1.1),
    "podcast":      dict(hook=1.2, context=1.2, emotion=1.0, info=1.1, story=1.1, clarity=0.9, visual=0.3, engagement=1.0, ending=1.1, standalone=1.2),
    "interview":    dict(hook=1.2, context=1.2, emotion=1.0, info=1.2, story=1.1, clarity=0.9, visual=0.3, engagement=1.0, ending=1.1, standalone=1.2),
    "educational":  dict(hook=1.1, context=1.3, emotion=0.6, info=1.6, story=0.6, clarity=1.0, visual=0.4, engagement=0.9, ending=1.1, standalone=1.3),
    "reaction":     dict(hook=1.1, context=0.8, emotion=1.4, info=0.5, story=0.6, clarity=0.7, visual=0.8, engagement=1.4, ending=0.9, standalone=0.8),
    "business":     dict(hook=1.2, context=1.2, emotion=0.8, info=1.4, story=0.9, clarity=0.9, visual=0.3, engagement=1.0, ending=1.0, standalone=1.2),
    "motivation":   dict(hook=1.3, context=1.1, emotion=1.3, info=0.8, story=1.0, clarity=0.9, visual=0.4, engagement=1.1, ending=1.1, standalone=1.1),
    "storytelling": dict(hook=1.1, context=1.3, emotion=1.1, info=0.6, story=1.7, clarity=0.9, visual=0.3, engagement=1.0, ending=1.3, standalone=1.1),
    "gaming":       dict(hook=1.2, context=0.7, emotion=1.4, info=0.3, story=0.6, clarity=0.4, visual=1.2, engagement=1.5, ending=0.9, standalone=0.6),
}
STYLE_WEIGHTS["vlog"] = {**STYLE_WEIGHTS["storytelling"], "visual": 1.25, "emotion": 1.2}
STYLE_WEIGHTS["comedy"] = {**STYLE_WEIGHTS["reaction"], "ending": 1.5, "story": 1.1}
DENSITY_MINUTES = {"low": 10.0, "normal": 5.0, "high": 2.5}


def _rx(phrases: list[str]) -> re.Pattern:
    alts = sorted((re.escape(p) for p in phrases), key=len, reverse=True)
    return re.compile(r"(?<![\w'])(?:" + "|".join(alts) + r")(?![\w'])")


RX = {name: _rx(lst) for name, lst in {
    "hook": L.HOOK_PHRASES, "surprise": L.SURPRISE, "laugh": L.LAUGH, "opinion": L.OPINION,
    "emotion": L.EMOTION, "info": L.INFO, "story": L.STORY, "motivation": L.MOTIVATION, "business": L.BUSINESS,
    "gaming": L.GAMING, "gta": L.GTA, "rage": L.RAGE, "fail": L.FAIL, "win": L.WIN, "scare": L.SCARE,
    "profanity": L.PROFANITY, "backref": L.BACKREF, "meta": L.META,
}.items()}
RX_NUM = re.compile(r"\b\d[\d,.]*\b|\b(?:hundred|thousand|million|billion|percent)\b")
RX_TOKEN = re.compile(r"[a-z0-9']+|[\u0900-\u0963\u0966-\u097f]+")
FEATS = ["n_words", "speech", "prob", "q", "excl", "you", "num", "content", "past", "idf", *RX.keys()]


@dataclass
class Sentence:
    start: float
    end: float
    text: str
    w0: int
    w1: int
    gap_before: float = 0.0
    gap_after: float = 0.0
    feats: dict[str, float] = field(default_factory=dict)


def build_sentences(words: list[dict], *, skip_fillers: bool=False) -> list[Sentence]:
    sents: list[Sentence] = []
    cur: list[int] = []

    def flush():
        if not cur:
            return
        ws = [words[k] for k in cur]
        text = "".join(w["w"] for w in ws).strip()
        sents.append(Sentence(ws[0]["s"], ws[-1]["e"], text, cur[0], cur[-1] + 1))
        cur.clear()

    for i, w in enumerate(words):
        if cur:
            gap = w["s"] - words[cur[-1]]["e"]
            dur = words[cur[-1]]["e"] - words[cur[0]]["s"]
            prev = words[cur[-1]]["w"].strip()
            nxt = w["w"].strip()
            if skip_fillers and 2<=len(cur)<=4 and gap>=.08:
                # Offer another opening after a repeated hesitation, never remove
                # anything inside the conversation or a single ambiguous "like".
                hesitant=[words[j]["w"].strip().lower().strip(",") for j in cur]
                if (len(set(hesitant))==1 and hesitant[0] in {"um","umm","uh","uhh","matlab","मतलब","like"}
                        and nxt.lower().strip(",")!=hesitant[0]):
                    flush()
            # Whisper sometimes returns long unpunctuated runs: fall back to pauses and capitals.
            cap_start = nxt[:1].isupper() and nxt not in ("I", "I'm", "I've", "I'll", "I'd")
            if (gap > 1.0 or (dur > 18 and prev.endswith((",", ";", ":")) and gap > 0.15) or dur > 30
                    or (dur > 8 and gap > 0.45) or (dur > 14 and gap > 0.25)
                    or (dur > 4 and cap_start and gap > 0.3 and not prev.endswith(","))):
                flush()
        cur.append(i)
        if w["w"].strip().endswith((".", "?", "!", "…", "।", "॥")) and not re.search(r"\b(?:mr|mrs|dr|st|vs)\.$", w["w"].strip().lower()):
            flush()
    flush()
    for k, s in enumerate(sents):
        s.gap_before = s.start - sents[k - 1].end if k else s.start
        s.gap_after = sents[k + 1].start - s.end if k + 1 < len(sents) else 3.0
    return sents


def _sentence_feats(s: Sentence, words: list[dict], idf: dict[str, float]) -> dict[str, float]:
    t = " " + s.text.lower() + " "
    toks = RX_TOKEN.findall(t)
    content = [x for x in toks if x not in L.STOPWORDS and len(x) > 2]
    ws = words[s.w0:s.w1]
    f: dict[str, float] = {
        "n_words": len(toks),
        "speech": sum(max(0.0, w["e"] - w["s"]) for w in ws),
        "prob": sum(w.get("p", 0.8) for w in ws),
        "q": t.count("?"), "excl": t.count("!"),
        "you": sum(1 for x in toks if x in ("you", "your", "you're", "yourself")),
        "num": len(RX_NUM.findall(t)), "content": len(content),
        "past": sum(1 for x in toks if x.endswith("ed") and len(x) > 4) + sum(1 for x in toks if x in ("was", "were", "had", "did", "said", "told", "went")),
        "idf": sum(idf.get(x, 0.0) for x in set(content)),
    }
    for name, rx in RX.items():
        f[name] = len(rx.findall(t))
    return f


def _first_token(text: str) -> str:
    m = RX_TOKEN.search(text.lower())
    return m.group(0) if m else ""


def _squash(x: float, k: float) -> float:
    return 100.0 * (1.0 - math.exp(-max(0.0, x) / k))


def _pct_rank(values: np.ndarray) -> np.ndarray:
    if len(values) <= 1:
        return np.full(len(values), 50.0)
    # Equal evidence must receive equal rank, independently of source order.
    ordered = np.sort(values)
    rank = (np.searchsorted(ordered, values) + np.searchsorted(ordered, values, side="right") - 1) / 2
    return 100.0 * rank / (len(values) - 1)


@dataclass
class Candidate:
    start: float
    end: float
    i: int  # first sentence index
    j: int  # last sentence index (inclusive), -1 if none
    origin: str
    peak: float | None = None
    dims: dict[str, float] = field(default_factory=dict)
    raw: dict[str, float] = field(default_factory=dict)
    evidence: list[tuple[float, str]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    score: float = 0.0


class Engine:
    def __init__(self, transcript: dict, audio: dict, visual: dict | None, faces: dict | None, prefs: dict,
                 duration: float):
        self.prefs = prefs
        self.duration = duration
        self.gaming = bool(prefs.get("gaming_mode")) or prefs.get("style") == "gaming"
        self.style = "gaming" if self.gaming and prefs.get("style", "general") == "general" else prefs.get("style", "general")
        self.weights = STYLE_WEIGHTS.get(self.style, STYLE_WEIGHTS["general"])
        self.min_d = float(prefs.get("min_duration", 15))
        self.max_d = float(prefs.get("max_duration", 60))
        self.target = float(prefs.get("target_duration", (self.min_d + self.max_d) / 2))
        if self.max_d < self.min_d + 3:
            self.max_d = self.min_d + 3
        self.audio = audio
        self.visual = visual
        self.faces = faces or {}
        self.words: list[dict] = [w for s in transcript.get("segments", []) for w in s.get("words", [])
                                  if w["e"] >= w["s"] >= 0 and w["w"].strip()]
        self.word_starts = [w["s"] for w in self.words]
        opts=prefs.get("quick") or {}
        self.sents = build_sentences(self.words,skip_fillers=opts.get("smart_edit") and opts.get("skip_fillers"))
        # document frequency at sentence level -> idf for topical salience
        df: dict[str, int] = {}
        for s in self.sents:
            for tok in set(RX_TOKEN.findall(s.text.lower())):
                if tok not in L.STOPWORDS and len(tok) > 2:
                    df[tok] = df.get(tok, 0) + 1
        n = max(1, len(self.sents))
        self.idf = {k: math.log(n / v) for k, v in df.items() if v >= 1}
        for s in self.sents:
            s.feats = _sentence_feats(s, self.words, self.idf)
        # prefix sums of sentence features
        self.prefix = {k: np.concatenate([[0.0], np.cumsum([s.feats[k] for s in self.sents])]) for k in FEATS}
        self.sent_starts = [s.start for s in self.sents]
        self.sent_mids = [(s.start + s.end) / 2 for s in self.sents]
        mot = visual["motion"] if visual is not None and len(visual["motion"]) else None
        self.motion = mot
        self.motion_med = float(np.median(mot)) + 1e-3 if mot is not None else 1.0
        self.cuts = np.asarray(visual["cuts"]) if visual is not None else np.array([])

    # ---- helpers --------------------------------------------------------------
    def _sum(self, feat: str, i: int, j: int) -> float:
        if j < i:
            return 0.0
        p = self.prefix[feat]
        return float(p[j + 1] - p[i])

    def _range_sents(self, start: float, end: float) -> tuple[int, int]:
        i = bisect.bisect_left(self.sent_mids, start)
        j = bisect.bisect_right(self.sent_mids, end) - 1
        return i, j

    def _audio(self, arr: str, a: float, b: float) -> np.ndarray:
        x = self.audio[arr]
        lo, hi = int(a / HOP), int(b / HOP)
        return x[max(0, lo):max(lo + 1, min(len(x), hi))]

    def _motion(self, a: float, b: float) -> np.ndarray | None:
        if self.motion is None:
            return None
        fps = self.visual["fps"]
        lo, hi = int(a * fps), int(b * fps)
        seg = self.motion[max(0, lo):max(lo + 1, min(len(self.motion), hi))]
        return seg if len(seg) else None

    def text(self, start: float, end: float) -> str:
        a = bisect.bisect_left(self.word_starts, start - 0.05)
        out = []
        for w in self.words[a:bisect.bisect_left(self.word_starts, end)]:
            if w["s"] >= end:
                break
            out.append(w["w"])
        return "".join(out).strip()

    def words_in(self, start: float, end: float) -> list[dict]:
        a = bisect.bisect_left(self.word_starts, start - 0.05)
        out = []
        for w in self.words[a:bisect.bisect_left(self.word_starts, end)]:
            if w["s"] >= end - 0.05:
                break
            out.append(w)
        return out

    # ---- candidate generation -----------------------------------------------
    def candidates(self, begin=0, stop=None, *, peaks=True) -> list[Candidate]:
        cands: list[Candidate] = []
        S = self.sents
        for i in range(begin, len(S) if stop is None else stop):
            s = S[i]
            if s.gap_before < 0.25 and _first_token(s.text) in L.DANGLING_START and i % 2:
                continue  # thin out obviously weak starts on long videos
            start = s.start - min(0.3, s.gap_before * 0.5)
            for j in range(i, len(S)):
                end = S[j].end + min(0.45, S[j].gap_after * 0.6)
                dur = end - start
                if dur > self.max_d:
                    break
                if dur >= self.min_d:
                    cands.append(Candidate(max(0.0, start), min(self.duration, end), i, j, "speech"))
        if peaks:
            cands.extend(self._peak_candidates())
        return cands

    def _quiet_point(self, a: float, b: float) -> float:
        seg = self._audio("rms_db", a, b)
        if not len(seg):
            return a
        return max(0.0, a) + int(np.argmin(seg)) * HOP

    def _snap_start(self, t: float) -> float:
        k = bisect.bisect_right(self.sent_starts, t + 2.0) - 1
        if 0 <= k < len(self.sents) and t - 4.0 <= self.sents[k].start <= t + 2.0:
            return max(0.0, self.sents[k].start - 0.2)
        return self._quiet_point(t - 2.0, t + 1.0)

    def _snap_end(self, t: float) -> float:
        for s in self.sents[max(0, bisect.bisect_left(self.sent_starts, t - 30)):]:
            if s.end >= t - 2.0:
                if s.end <= t + 4.0:
                    return s.end + 0.35
                break
        return self._quiet_point(t - 1.0, t + 3.0)

    def peaks(self) -> list[float]:
        ex = self.audio["excite"]
        if not len(ex):
            return []
        sm = np.convolve(ex, np.ones(7) / 7, mode="same")
        thr = 2.2 if self.gaming else 2.5
        idx = np.where(sm > thr)[0]
        peaks: list[float] = []
        last = -1e9
        for k in idx:
            t = k * HOP
            if t - last < 20:
                if sm[k] > sm[int(last / HOP)]:
                    peaks[-1] = t
                    last = t
                continue
            peaks.append(t)
            last = t
        if self.gaming and self.motion is not None:
            fps = self.visual["fps"]
            msm = np.convolve(self.motion, np.ones(5) / 5, mode="same")
            mthr = max(3.0 * self.motion_med, float(np.percentile(msm, 97)))
            for k in np.where(msm > mthr)[0][::max(1, int(fps * 10))]:
                t = k / fps
                if all(abs(t - p) > 15 for p in peaks):
                    peaks.append(float(t))
        return sorted(peaks)

    def _peak_candidates(self) -> list[Candidate]:
        out = []
        leads = (8, 14, 22) if self.gaming else (12, 20)
        tails = (5, 10) if self.gaming else (6,)
        for p in self.peaks():
            for lead in leads:
                for tail in tails:
                    st = self._snap_start(max(0.0, p - lead))
                    en = self._snap_end(min(self.duration, p + tail))
                    if en - st > self.max_d:
                        st = max(0.0, en - self.max_d)
                    if en - st < self.min_d:
                        en = min(self.duration, st + self.min_d)
                    if en - st < self.min_d * 0.9:
                        continue
                    i, j = self._range_sents(st, en)
                    out.append(Candidate(st, en, i, j, "reaction", peak=p))
        return out

    # ---- scoring -----------------------------------------------------------------
    def score(self, cands: list[Candidate]) -> None:
        for c in cands:
            self._score_one(c)
        if not cands:
            return
        # Blend absolute evidence with rank relative to this video so scores
        # are comparable inside one project.
        for d in ("emotion", "info", "story", "engagement"):
            vals = np.array([c.raw[d] for c in cands])
            pct = _pct_rank(vals)
            for c, p in zip(cands, pct):
                c.dims[d] = round(0.6 * c.dims[d] + 0.4 * p, 1)
        prefs = set(self.prefs.get("preferred_moments") or [])
        wsum = sum(self.weights.values())
        for c in cands:
            base = sum(c.dims[d] * self.weights[d] for d in DIMS) / wsum
            dur = c.end - c.start
            fit = math.exp(-(((dur - self.target) / max(5.0, 0.45 * self.target)) ** 2))
            base *= 0.82 + 0.18 * fit
            sil = c.raw.get("silence", 0.0)
            if sil > 0.3 and not (self.gaming and c.raw.get("motion_ratio", 0) > 1.3):
                base *= max(0.55, 1 - (sil - 0.3))
                c.evidence.append((-1, f"{sil:.0%} silence"))
            meta = c.raw.get("meta", 0.0)
            if meta:
                base *= max(0.6, 1 - 0.15 * meta)  # intros, outros, sponsor reads, "subscribe"
            boost = min(12.0, 6.0 * len(prefs & set(c.tags)))
            c.score = round(min(100.0, max(0.0, base + boost)), 1)

    def _score_one(self, c: Candidate) -> None:
        S = self.sents
        dur = max(0.1, c.end - c.start)
        i, j = c.i, c.j
        has_text = j >= i and i < len(S)
        nw = self._sum("n_words", i, j) if has_text else 0.0
        per100 = 100.0 / max(25.0, nw)
        F = {k: self._sum(k, i, j) for k in FEATS} if has_text else {k: 0.0 for k in FEATS}
        ev = c.evidence
        excite = self._audio("excite", c.start, c.end)
        silent = self._audio("silent", c.start, c.end)
        hot = float(np.mean(excite > 2.7)) if len(excite) else 0.0  # frames ≥ +8 dB over normal speech
        peak = float(np.percentile(excite, 97)) if len(excite) else 0.0
        start_ex = float(np.mean(self._audio("excite", c.start, c.start + 3.0)))
        silence = float(np.mean(silent)) if len(silent) else 0.0
        mot = self._motion(c.start, c.end)
        motion_ratio = float(np.mean(mot) / self.motion_med) if mot is not None else 1.0
        bright = None
        if self.visual is not None and len(self.visual.get("brightness", [])):
            fps = self.visual["fps"]
            b = self.visual["brightness"][int(c.start * fps):int(c.end * fps) + 1]
            bright = float(np.mean(b)) if len(b) else None
        cuts = int(np.sum((self.cuts >= c.start) & (self.cuts < c.end))) if len(self.cuts) else 0
        c.raw.update(silence=silence, motion_ratio=motion_ratio, hot=hot, peak=peak, meta=F["meta"])
        if F["meta"]:
            ev.append((-1, "contains intro/outro or channel housekeeping"))

        first = S[i] if has_text else None
        last = S[j] if has_text else None
        first_tok = _first_token(first.text) if first else ""
        dangling = first_tok in L.DANGLING_START
        pronoun = first_tok in L.PRONOUN_START
        at_start = bool(first) and abs(c.start - first.start) < 0.8
        at_end = bool(last) and abs(c.end - last.end) < 0.8
        terminal = bool(last) and last.text.rstrip().endswith((".", "!", "?", "…", "।", "॥"))

        # Hook -------------------------------------------------------------
        h = 0.0
        if first:
            f = first.feats
            if f["hook"]:
                h += 1.0; ev.append((2.2, f"opens with a hook phrase (“{_clip(first.text)}”)"))
            if f["surprise"]:
                h += 0.8; ev.append((1.6, "surprising opener"))
            if f["q"]:
                h += 0.8; ev.append((1.5, f"opens with a question (“{_clip(first.text)}”)"))
            h += min(0.6, 0.3 * f["you"]) + min(0.4, 0.2 * f["num"])
            if f["n_words"] <= 12:
                h += 0.4
            if dangling:
                h -= 0.9
            if self.gaming and (f["gaming"] + f["gta"]):
                h += 0.5
        if start_ex > 1.5:
            h += 0.7; ev.append((1.4, "starts on a loud, energetic moment"))
        if not first and c.peak is not None:
            h += 0.5
        dims = {"hook": _squash(h, 1.2)}

        # Context completeness ------------------------------------------------
        ctx = 1.0
        if dangling:
            ctx -= 0.7; ev.append((-1, f"starts with “{first_tok}”"))
        elif pronoun:
            ctx -= 0.35
        if first and first.gap_before >= 0.6:
            ctx += 0.4
        if terminal and at_end:
            ctx += 0.4
        if last and last.gap_after >= 0.5:
            ctx += 0.3
        if at_start:
            ctx += 0.15
        ctx -= 0.4 * min(2, F["backref"])
        if not has_text:
            ctx = 1.2 if self.gaming else 0.6
        dims["context"] = 100 * float(np.clip(ctx / 2.1, 0, 1))
        if dims["context"] >= 85:
            ev.append((1.0, "clear beginning and ending"))

        # Emotion --------------------------------------------------------------
        prof_w = 0.9 if self.gaming else 0.3
        emo_txt = (F["emotion"] + 2 * F["laugh"] + F["surprise"] + prof_w * F["profanity"] + 0.5 * F["excl"]
                   + (1.2 * (F["rage"] + F["scare"]) if self.gaming else 0)) * per100
        emo_aud = 6 * hot + 0.5 * max(0.0, peak - 3.0)
        emo = emo_txt + emo_aud
        c.raw["emotion"] = emo
        dims["emotion"] = _squash(emo, 3.0)
        if F["laugh"]:
            ev.append((2.0, "laughter / funny moment"))
        if hot > 0.1:
            ev.append((1.8, f"high vocal energy ({hot:.0%} of the clip well above normal volume)"))
        if F["emotion"] * per100 > 2:
            ev.append((1.2, "emotional language"))

        # Information -------------------------------------------------------------
        density = F["content"] / max(1.0, nw)
        info = (F["info"] + 0.5 * F["num"] + 0.5 * F["business"]) * per100 + 2.0 * density
        c.raw["info"] = info
        dims["info"] = _squash(info, 4.0) if has_text else 0.0
        if F["info"] * per100 > 3:
            ev.append((1.3, "explains something concrete"))

        # Story -------------------------------------------------------------------
        story = (1.5 * F["story"] + 0.15 * F["past"]) * per100 + (0.3 if dur > 35 else 0.0)
        c.raw["story"] = story
        dims["story"] = _squash(story, 3.0) if has_text else 0.0
        if F["story"] >= 2:
            ev.append((1.6, "tells a story"))

        # Audio clarity -------------------------------------------------------------
        speech_ratio = min(1.0, F["speech"] / dur)
        prob = F["prob"] / max(1.0, nw) if nw else 0.0
        need = 0.35 if self.gaming else 0.7
        clarity = 0.45 * min(1.0, speech_ratio / need) + 0.35 * prob + 0.2 * (1 - silence)
        dims["clarity"] = 100 * clarity if has_text else (55.0 if self.gaming else 20.0)

        # Visual -----------------------------------------------------------------------
        if self.gaming:
            vis = 45 + 30 * min(1.0, max(0.0, motion_ratio - 0.6)) + min(15.0, 3.0 * cuts)
            if motion_ratio > 1.6:
                ev.append((1.5, f"intense on-screen action ({motion_ratio:.1f}× normal motion)"))
        else:
            vis = 55 + 30 * float(self.faces.get("face_ratio", 0.5))
            cut_rate = cuts / dur * 30
            vis -= max(0.0, cut_rate - 5) * 4
            if mot is not None and motion_ratio < 0.15:
                vis -= 25  # frozen / static screen
        if bright is not None and bright < 30:
            vis -= 25
        dims["visual"] = float(np.clip(vis, 0, 100))

        # Engagement ------------------------------------------------------------------
        sal = F["idf"] / max(1.0, F["content"]) if F["content"] else 0.0
        eng = (0.6 * F["q"] + 0.25 * F["you"] + 1.5 * F["laugh"] + F["opinion"] + 0.8 * F["surprise"]) * per100
        eng += 4 * hot + 0.25 * sal
        if self.style == "motivation":
            eng += F["motivation"] * per100
        if self.gaming:
            eng += (F["gaming"] + 0.6 * F["gta"] + F["win"] + F["fail"]) * per100 * 0.8
            if c.peak is not None:
                eng += 1.0
        c.raw["engagement"] = eng
        dims["engagement"] = _squash(eng, 3.5)
        if F["opinion"]:
            ev.append((1.5, "strong opinion"))

        # Ending ---------------------------------------------------------------------------
        end_s = 0.0
        if last:
            if terminal:
                end_s += 0.5
            if last.gap_after >= 0.5:
                end_s += 0.3
            lt = RX_TOKEN.findall(last.text.lower())
            if lt and lt[-1] not in ("and", "but", "so", "because", "the", "a", "to", "of", "or", "like"):
                end_s += 0.2
            if last.feats["laugh"] or last.feats["excl"]:
                end_s += 0.2; ev.append((1.1, "ends on a punchline/reaction"))
            if last.feats["q"] and not terminal:
                end_s -= 0.2
        else:
            end_s = 0.55
        after = self._audio("excite", c.end, c.end + 1.5)
        if len(after) and float(np.mean(after)) > 1.8:
            end_s -= 0.35; ev.append((-1, "a reaction continues after the cut"))
        dims["ending"] = 100 * float(np.clip(end_s, 0, 1))

        # Standalone ------------------------------------------------------------------------
        st = 1.0 - 0.3 * pronoun - 0.4 * dangling - 0.3 * min(2, F["backref"])
        if has_text and j - i >= 1:
            st += 0.2
        if not has_text:
            st = 0.75 if self.gaming else 0.3
        dims["standalone"] = 100 * float(np.clip(st / 1.2, 0, 1))

        c.dims = {k: round(float(v), 1) for k, v in dims.items()}

        # Moment categories -------------------------------------------------------------
        tags = []
        if F["laugh"]: tags.append("funny")
        if F["surprise"]: tags.append("surprising")
        strict = 2.0 if self.gaming else 1.0  # gaming talk rarely is a lecture/opinion piece
        if F["opinion"] >= strict: tags.append("opinion")
        if F["story"] >= 2: tags.append("story")
        if F["info"] * per100 > 3 * strict: tags.append("educational")
        if F["emotion"] * per100 > 2: tags.append("emotional")
        if hot > 0.1 or peak > 3.8: tags.append("high-energy")
        if dims["hook"] > 60: tags.append("hook")
        if F["motivation"] * per100 > 2: tags.append("motivational")
        if c.peak is not None: tags.append("reaction")
        if self.gaming:
            if F["rage"] or (F["profanity"] and hot > 0.1): tags.append("rage")
            if F["win"]: tags.append("win")
            if F["fail"]: tags.append("fail")
            # sudden onset: quiet → very loud within ~1 s
            onset = 0.0
            if len(excite) > 12:
                sm = np.convolve(excite, np.ones(3) / 3, mode="same")
                lagmin = np.minimum.reduce([np.roll(sm, k) for k in range(3, 11)])
                onset = float(np.max((sm - lagmin)[10:]))
            if F["scare"] >= 2 or (F["scare"] and onset > 4.5) or onset > 6.0: tags.append("jumpscare")
            if "win" in tags and hot > 0.1: tags.append("clutch")
            if F["gta"] >= 2: tags.append("gta-action")
            if motion_ratio > 1.6: tags.append("action")
        c.tags = list(dict.fromkeys(tags))

    # ---- selection ------------------------------------------------------------------
    def select(self, cands: list[Candidate], count: int, exclude: list[tuple[float, float]] | None = None,
               avoid: list[tuple[float, float]] | None = None) -> list[Candidate]:
        exclude = list(exclude or [])
        avoid = list(avoid or [])
        picked: list[Candidate] = []
        picked_sets: list[set[str]] = []
        for c in sorted(cands, key=lambda x: x.score, reverse=True):
            if len(picked) >= count:
                break
            self._refine(c)
            if c.end - c.start < self.min_d - 0.001:
                continue
            if any(_overlap(c.start, c.end, a, b) > 0.3 for a, b in exclude):
                continue
            if any(_overlap(c.start, c.end, a, b) > 0.6 for a, b in avoid):
                continue
            if any(_overlap(c.start, c.end, p.start, p.end) > 0 for p in picked):
                continue
            toks = {t for t in RX_TOKEN.findall(self.text(c.start, c.end).lower())
                    if t not in L.STOPWORDS and len(t) > 3}
            if toks and any(len(toks & s) / max(1, len(toks | s)) > 0.45 for s in picked_sets):
                continue  # repeats an idea we already picked
            picked.append(c)
            picked_sets.append(toks)
        return picked

    def _refine(self, c: Candidate) -> None:
        # Drop leading filler words ("um", "uh") so clips start on real content.
        ws = self.words_in(c.start, c.end)
        k = 0
        while k < len(ws) - 3 and ws[k]["w"].lower().strip(" ,.!?-") in ("", "um", "uh", "uhm", "erm", "hmm", "mm"):
            k += 1
        if k and ws[k]["s"] - c.start < 4 and c.end - ws[k]["s"] >= self.min_d:
            c.start = max(0.0, ws[k]["s"] - 0.15)
        # Include a reaction that would otherwise be cut off.
        after = self._audio("excite", c.end, c.end + 2.5)
        if len(after) and float(np.mean(after)) > 1.8 and c.end - c.start + 2.5 <= self.max_d + 3:
            quiet = np.where(after < 0.5)[0]
            ext = (quiet[0] * HOP + 0.3) if len(quiet) else 2.5
            c.end = min(self.duration, c.start + self.max_d, c.end + ext)

    def reason(self, c: Candidate) -> str:
        pos = sorted({(w, e) for w, e in c.evidence if w > 0}, key=lambda x: -x[0])
        neg = [e for w, e in c.evidence if w < 0]
        parts = [e for _, e in pos[:3]]
        if not parts:
            best = max(DIMS, key=lambda d: c.dims.get(d, 0) * self.weights[d])
            parts = [f"strongest signal: {DIM_LABELS[best].lower()} ({c.dims[best]:.0f}/100)"]
        s = "; ".join(parts)
        s = s[0].upper() + s[1:]
        if c.peak is not None:
            s += f". Built around the reaction peak at {_ts(c.peak)}"
        if neg:
            s += f". Watch out: {', '.join(dict.fromkeys(neg))}"
        return s + "."


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    return inter / max(0.1, min(a1 - a0, b1 - b0))


def _clip(text: str, n: int = 60) -> str:
    text = text.strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _ts(t: float) -> str:
    t = int(t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def target_count(prefs: dict, duration: float) -> int:
    n = prefs.get("clip_count")
    if isinstance(n, (int, float)) and n > 0:
        return int(n)
    per = DENSITY_MINUTES.get(prefs.get("density", "normal"), 5.0)
    return int(np.clip(round(duration / 60 / per), 3, 60))


def run(transcript: dict, audio: dict, visual: dict | None, faces: dict | None, prefs: dict, duration: float,
        exclude: list[tuple[float, float]] | None = None, avoid: list[tuple[float, float]] | None = None,
        count: int | None = None) -> tuple[Engine, list[Candidate], list[Candidate]]:
    eng = Engine(transcript, audio, visual, faces, prefs, duration)
    cands = eng.candidates()
    eng.score(cands)
    picked = [] if count == 0 else eng.select(cands, count or target_count(prefs, duration), exclude, avoid)
    return eng, cands, picked
