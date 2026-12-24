"""Local (no-API) social metadata: title, hook, Shorts title, description, hashtags, caption.

Everything is derived from the clip's own transcript and detected moment tags —
nothing is invented. An optional LLM pass (llm.py) can rewrite these.
"""
from __future__ import annotations

import re
from collections import Counter

from . import lexicon as L

TAG_TITLES = {
    "rage": "Rage moment", "clutch": "Clutch play", "win": "Big win", "fail": "Epic fail",
    "jumpscare": "Jumpscare reaction", "funny": "Funny moment", "action": "Action moment",
    "reaction": "Reaction", "gta-action": "GTA chaos", "story": "Story time", "high-energy": "High-energy moment",
}
RX_FILLER = re.compile(r"\b(?:um+|uh+|uhm|erm|hmm|you know|i mean)\b[,.]?\s*", re.I)


def clean(text: str) -> str:
    t = RX_FILLER.sub("", text)
    t = re.sub(r"\s+", " ", t).strip(" ,")
    return t[:1].upper() + t[1:] if t else t


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।॥])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 3]


def _shorten(s: str, max_words: int = 10, max_chars: int = 70) -> str:
    s = clean(s).rstrip(",;:")
    words = s.split()
    if len(words) > max_words:
        s = " ".join(words[:max_words]).rstrip(",.;:") + "…"
    if len(s) > max_chars:
        s = s[: max_chars - 1].rsplit(" ", 1)[0] + "…"
    return s


def keywords(text: str, n: int = 5, idf: dict[str, float] | None = None) -> list[str]:
    toks = [t for t in re.findall(r"[a-z][a-z0-9']+|[\u0900-\u0963\u0966-\u097f]+", text.lower()) if t not in L.STOPWORDS and len(t) > 3]
    c = Counter(toks)
    scored = {w: f * (idf.get(w, 1.0) if idf else 1.0) for w, f in c.items()}
    return [w for w, _ in sorted(scored.items(), key=lambda x: -x[1])[:n]]


def _hashtag(w: str) -> str:
    return "#" + re.sub(r"[^a-z0-9\u0900-\u0963\u0966-\u097f]", "", w.lower())


_INTRO = re.compile(
    r"^(?:(?:hi|hello|hey)(?: there| guys| everyone)?[,!.]?\s+)?(?:(?:my name is|my name's|i'm|i am)\s+[\w'-]+"
    r"(?:\s+[\w'-]+)?[,.]?\s*)?(?:and\s+)?(?:my question is|i want to ask|i wanted to ask|i was wondering)[,:]?\s*",
    re.I)
_GREETING = re.compile(r"^(?:hi|hello|hey|so|okay|ok|well|yeah)[,!.]?\s+(?:\w+[,!.]\s+)?", re.I)


def _strip_intro(s: str) -> str:
    """Drop self-introductions/greetings so titles start at the actual question or statement."""
    out = _INTRO.sub("", s.strip())
    if out == s.strip():
        out = _GREETING.sub("", out) if len(out.split()) > 6 else out
    out = out.strip(" ,")
    return (out[:1].upper() + out[1:]) if out else ""


def _gta_tags(text: str) -> list[str]:
    low = text.lower()
    if not re.search(r"\bgta\b|grand theft", low):
        return []
    if re.search(r"\bgta\s*(6|vi)\b|gta6|gtavi", low):
        return ["#gta6", "#gta"]
    if re.search(r"\bgta\s*(5|v)\b|gta5|gtav\b|gta online", low):
        return ["#gta5", "#gta"]
    return ["#gta"]


def generate(text: str, tags: list[str], style: str, gaming: bool, project_name: str,
             idf: dict[str, float] | None = None, avoid_titles: set[str] | None = None) -> dict:
    sents = [s for s in (_strip_intro(x) for x in sentences(text)) if s]
    avoid = {t.lower() for t in (avoid_titles or set())}
    if sents:
        # Best title line: short, contains a hook/question/surprise, near the start.
        def line_score(i_s):
            i, s = i_s
            low = s.lower()
            sc = 0.0
            sc += 2.0 if "?" in s else 0
            sc += 1.5 * any(p in low for p in L.HOOK_PHRASES + L.SURPRISE + L.OPINION)
            sc += 1.0 if 4 <= len(s.split()) <= 12 else 0
            sc -= 0.15 * i
            return sc
        ranked = [s for _, s in sorted(enumerate(sents[:8]), key=line_score, reverse=True)]
        title = _shorten(ranked[0], 9, 60)
        for cand in ranked:
            t = _shorten(cand, 9, 60)
            if t.lower() not in avoid:
                title = t
                break
        hook = _shorten(sents[0], 14, 90)
    else:
        top = next((TAG_TITLES[t] for t in tags if t in TAG_TITLES), "Highlight")
        title = f"{top} — {project_name}"[:70]
        hook = title
    kws = keywords(text, 4, idf)
    tagset = list(dict.fromkeys(
        ([_hashtag(k) for k in kws[:3]]) +
        [_hashtag(t) for t in L.STYLE_HASHTAGS.get("gaming" if gaming else style, [])] +
        (_gta_tags(project_name + " " + text) if gaming else []) +
        [_hashtag(t) for t in tags if t in ("funny", "clutch", "rage", "fail", "jumpscare", "story")] +
        ["#shorts"]))[:8]
    desc_bits = [clean(s) for s in sents[:2]] if sents else [f"{title}."]
    description = " ".join(desc_bits)
    if len(description) > 220:
        description = description[:219].rsplit(" ", 1)[0] + "…"
    shorts_title = (title.rstrip("…") + " #shorts")[:100]
    caption = f"{hook} {' '.join(tagset)}".strip()
    return {"title": title, "hook": hook, "shorts_title": shorts_title, "description": description,
            "hashtags": tagset, "caption": caption, "source": "local"}
