"""Caption styling, line breaking and ASS subtitle generation.

`layout()` is the single source of truth for how words are grouped into caption
pages: the editor preview renders its JSON, and `to_ass()` burns the very same
pages into the video with libass (via FFmpeg's `ass` filter).

Fonts are referenced by name only (fonts that ship with Windows, e.g. Arial,
Impact, Segoe UI, Georgia, Verdana). No font files are bundled.
"""
from __future__ import annotations

import copy
import re
from typing import Any

from .script_text import display

FONTS = ["Nirmala UI", "Arial", "Arial Black", "Impact", "Segoe UI", "Segoe UI Black", "Segoe UI Semibold", "Verdana",
         "Tahoma", "Trebuchet MS", "Georgia", "Bahnschrift", "Calibri", "Cambria", "Consolas", "Comic Sans MS"]

BASE: dict[str, Any] = {
    "preset": "bold_highlight", "enabled": True, "font_family": "Arial Black", "font_size": 86, "bold": True,
    "uppercase": True, "text_color": "#FFFFFF", "highlight_color": "#FFE14D", "outline_color": "#000000",
    "outline_width": 6, "shadow": 2, "shadow_color": "#000000", "background": "none", "bg_color": "#000000",
    "bg_opacity": 0.55, "position_y": 70, "max_chars": 16, "max_lines": 2, "animation": "highlight",
    "letter_spacing": 0, "timing_offset": 0.0, "safe_area": True,
}

# Sizes are in px for a 1080-px short side (1080x1920 vertical). Default positions sit
# just above the platform caption/username block.
PRESETS: dict[str, dict[str, Any]] = {
    "clean_white": {"font_family": "Segoe UI Semibold", "font_size": 70, "bold": False, "uppercase": False,
                    "text_color": "#FFFFFF", "highlight_color": "#FFFFFF", "outline_width": 4, "shadow": 1,
                    "animation": "none", "max_chars": 22, "max_lines": 2, "position_y": 70},
    "viral_bold":dict(font_size=78,animation="pop",outline_width=5,max_chars=16,shadow=2,uppercase=False),
    "hindi_bold":dict(font_family="Nirmala UI",font_size=84,animation="pop",max_chars=19,uppercase=False,letter_spacing=0),
    "bold_highlight": {},
    "gaming": {"font_family": "Impact", "font_size": 94, "bold": False, "uppercase": True,
               "text_color": "#FFFFFF", "highlight_color": "#39FF14", "outline_width": 7, "shadow": 4,
               "animation": "pop", "max_chars": 14, "max_lines": 2, "position_y": 72},
    "podcast": {"font_family": "Segoe UI Black", "font_size": 66, "bold": True, "uppercase": False,
                "text_color": "#FFFFFF", "highlight_color": "#7DD3FC", "outline_width": 0, "shadow": 0,
                "background": "box", "bg_color": "#111111", "bg_opacity": 0.72, "animation": "highlight",
                "max_chars": 22, "max_lines": 2, "position_y": 71},
    "minimal": {"font_family": "Segoe UI", "font_size": 60, "bold": False, "uppercase": False,
                "text_color": "#FFFFFF", "highlight_color": "#FFFFFF", "outline_width": 0, "shadow": 3,
                "animation": "none", "max_chars": 26, "max_lines": 2, "position_y": 73},
    "cinematic": {"font_family": "Georgia", "font_size": 62, "bold": False, "uppercase": False,
                  "text_color": "#F3E9D2", "highlight_color": "#F3E9D2", "outline_width": 2,
                  "outline_color": "#1A1208", "shadow": 2, "animation": "fade", "max_chars": 28, "max_lines": 2,
                  "letter_spacing": 1, "position_y": 73},
    "karaoke": {"font_family": "Verdana", "font_size": 70, "bold": True, "uppercase": False,
                "text_color": "#FFD60A", "highlight_color": "#FFD60A", "outline_width": 5,
                "animation": "karaoke", "max_chars": 18, "max_lines": 2, "position_y": 70,
                "unsung_color": "#FFFFFF"},
    "custom": {},
}
PRESET_LABELS = {"viral_bold":"Viral Bold","hindi_bold":"Hindi Bold","clean_white": "Clean White", "bold_highlight": "Bold Highlight", "gaming": "Gaming",
                 "podcast": "Podcast", "minimal": "Minimal", "cinematic": "Cinematic", "karaoke": "Karaoke",
                 "custom": "Custom"}
ANIMATIONS = ["none", "highlight", "pop", "karaoke", "word", "fade"]


def preset(name: str) -> dict[str, Any]:
    s = copy.deepcopy(BASE)
    s.update(PRESETS.get(name, {}))
    s["preset"] = name
    s.setdefault("unsung_color", "#FFFFFF")
    return s


def normalize(style: dict | None, gaming: bool = False) -> dict[str, Any]:
    base = preset((style or {}).get("preset") or ("gaming" if gaming else "bold_highlight"))
    base.update({k: v for k, v in (style or {}).items() if v is not None})
    base["max_chars"] = int(max(6, min(60, base["max_chars"])))
    base["max_lines"] = int(max(1, min(3, base["max_lines"])))
    return base


NARROW_FONTS = {"Impact", "Bahnschrift"}
WIDE_FONTS = {"Arial Black", "Segoe UI Black", "Verdana"}


def char_width(style: dict) -> float:
    """Rough average glyph width (in reference px) — enough to keep lines inside the frame."""
    f = style["font_family"]
    k = 0.50 if f in NARROW_FONTS else 0.66 if f in WIDE_FONTS else 0.56
    if style.get("uppercase"):
        k *= 1.12
    return style["font_size"] * k + style.get("letter_spacing", 0)


def fit_to_frame(style: dict, width: int, height: int) -> dict:
    """Return a copy of the style adjusted for the output frame:
    * line length limited so text stays inside the horizontal safe margins,
    * vertical position clamped so the whole caption block avoids the platform UI zones
      (Reels/Shorts/TikTok header, caption/username block and action buttons).
    """
    from .reframe import SAFE_AREAS
    s = dict(style)
    ref = min(width, height) / 1080.0
    aspect = "9:16" if width < height else "1:1" if width == height else "16:9"
    safe = SAFE_AREAS[aspect]
    # symmetric horizontal margins (the right-side action buttons decide the margin on vertical video)
    margin = max(safe["left"], safe["right"]) if s.get("safe_area", True) else 0.04
    usable_ref = width * (1 - 2 * margin) / ref
    s["max_chars"] = int(max(6, min(s["max_chars"], usable_ref // max(1.0, char_width(s)))))
    if s.get("safe_area", True):
        line_h = s["font_size"] * 1.22 * ref / height
        pad = (28 * ref / height) if s.get("background") == "box" else (s["outline_width"] * 2 * ref / height)
        half = (s["max_lines"] * line_h) / 2 + pad
        lo = (safe["top"] + half) * 100
        hi = (1 - safe["bottom"] - half) * 100
        s["position_y"] = round(min(max(float(s["position_y"]), lo), max(lo, hi)), 2)
    return s


def _token(w: str, upper: bool) -> str:
    t = w.strip()
    return t.upper() if upper else t


def layout(words: list[dict], clip_start: float, clip_end: float, style: dict) -> list[dict]:
    """Group clip words into caption pages. Times are relative to clip start."""
    off = float(style.get("timing_offset", 0) or 0)
    ws = []
    for w in words:
        s, e = w["s"] - clip_start + off, w["e"] - clip_start + off
        if e <= 0 or s >= clip_end - clip_start:
            continue
        text = _token(display(w["w"],style,not ws or ws[-1]["w"].endswith((".","?","!","।"))), bool(style.get("uppercase")))
        if text and ws and s==e and s-ws[-1]["e"]<.5:
            # Whisper occasionally emits a high-confidence token with a point timestamp.
            # Keep it with its neighbour, without inventing a separate animation.
            ws[-1]["w"]+=(" " if w["w"][:1].isspace() else "")+text
            ws[-1]["e"]=max(ws[-1]["e"],e)
            continue
        if text and ws and re.match(r"^[,.'’%:;!?)\-]", text) and not w["w"][:1].isspace():
            # Whisper sub-word continuation ("18" + ",000", "it" + "'s"): glue it to the previous word
            ws[-1]["w"] += text
            ws[-1]["e"] = round(max(ws[-1]["e"], e), 3)
            continue
        if text:
            ws.append({"s": max(0.0, round(s, 3)), "e": round(max(s + 0.05, e), 3), "w": text})
    pages: list[dict] = []
    max_chars, max_lines = style["max_chars"], style["max_lines"]
    lines: list[list[dict]] = [[]]

    def line_len(line):
        return sum(len(x["w"]) for x in line) + max(0, len(line) - 1)

    def flush():
        nonlocal lines
        flat = [x for ln in lines for x in ln]
        if flat:
            pages.append({"start": flat[0]["s"], "end": flat[-1]["e"],
                          "lines": [[dict(x) for x in ln] for ln in lines if ln]})
        lines = [[]]

    for k, w in enumerate(ws):
        if style.get("caption_script") and sum(len(line) for line in lines)>=6:
            flush()
        cur = lines[-1]
        if cur and line_len(cur) + 1 + len(w["w"]) > max_chars:
            if len(lines) >= max_lines:
                flush()
            else:
                lines.append([])
        if pages or any(lines):
            prev = ws[k - 1] if k else None
            if prev and w["s"] - prev["e"] > 0.8 and any(lines):
                flush()
        lines[-1].append(w)
        if re.search(r"[.!?…।॥]$", w["w"]) and sum(len(l) for l in lines) >= 2:
            flush()
    flush()
    # Hold each page on screen until the next one starts (max 0.6 s gap fill).
    for i, p in enumerate(pages):
        nxt = pages[i + 1]["start"] if i + 1 < len(pages) else p["end"] + 0.6
        p["end"] = round(min(nxt, p["end"] + 0.6), 3)
    return pages


def _ass_color(hex_color: str, alpha: float = 1.0) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = int(round((1 - max(0.0, min(1.0, alpha))) * 255))
    return f"&H{a:02X}{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(t: str) -> str:
    return t.replace("\\", "/").replace("{", "(").replace("}", ")")


def to_ass(pages: list[dict], style: dict, width: int, height: int, watermark: dict | None = None) -> str:
    scale = min(width, height) / 1080.0  # sizes refer to the short side (1080 on every 1080p format)
    if any(re.search(r"[\u0900-\u097f]", w["w"]) for p in pages for ln in p["lines"] for w in ln):
        style = dict(style, font_family="Nirmala UI", letter_spacing=0)
    fs = int(round(style["font_size"] * scale))
    outline = round(style["outline_width"] * scale, 1)
    shadow = round(style["shadow"] * scale, 1)
    primary = _ass_color(style["text_color"])
    secondary = _ass_color(style.get("unsung_color", "#FFFFFF"))
    if style.get("animation")=="karaoke" and "caption_script" in style:
        primary=_ass_color(style["highlight_color"])
        secondary=_ass_color(style["text_color"])
    if style.get("background") == "box":
        border_style, outline_col = 3, _ass_color(style["bg_color"], style["bg_opacity"])
        outline = max(outline, round(14 * scale, 1))
        back = _ass_color(style["bg_color"], style["bg_opacity"])
    else:
        border_style, outline_col = 1, _ass_color(style["outline_color"])
        back = _ass_color(style["shadow_color"], 0.6)
    bold = -1 if style.get("bold") else 0
    sp = style.get("letter_spacing", 0) * scale
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: Cap,{style['font_family']},{fs},{primary},{secondary},{outline_col},{back},{bold},0,0,0,100,100,"
        f"{sp:.1f},0,{border_style},{outline},{shadow},5,40,40,40,1",
    ]
    if watermark and watermark.get("text"):
        wfs = int(round(watermark.get("size", 36) * scale))
        wa = float(watermark.get("opacity", 0.6))
        align = {"top-left": 7, "top-right": 9, "bottom-left": 1, "bottom-right": 3}.get(
            watermark.get("position", "top-right"), 9)
        lines.append(f"Style: Mark,Segoe UI Semibold,{wfs},{_ass_color('#FFFFFF', wa)},{_ass_color('#FFFFFF', wa)},"
                     f"{_ass_color('#000000', wa * 0.6)},{_ass_color('#000000', 0)},0,0,0,0,100,100,0,0,1,"
                     f"{round(2 * scale, 1)},0,{align},{int(40 * scale)},{int(40 * scale)},{int(60 * scale)},1")
    lines += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    pos = f"\\pos({width // 2},{int(height * style['position_y'] / 100)})"
    hl = _ass_color(style["highlight_color"])
    anim = style.get("animation", "none")

    def render(page, active: int | None = None, reveal: int | None = None) -> str:
        out_lines, idx = [], 0
        for ln in page["lines"]:
            toks = []
            for w in ln:
                t = _esc(w["w"])
                # Shrink an indivisible name rather than splitting it into invented word times.
                if len(w["w"])>style["max_chars"]:
                    shrink=max(15,int(96*style["max_chars"]/len(w["w"])))
                    t=f"{{\\fs{max(8,int(fs*shrink/100))}}}"+t+f"{{\\fs{fs}}}"
                if reveal is not None and idx > reveal:
                    t = "{\\alpha&HFF&}" + t + "{\\alpha&H00&}"
                elif active is not None and idx == active:
                    if anim == "pop":
                        amount=style.get("animation_strength",12)
                        strong=style.get("emphasis") and re.search(r"[!?0-9]|clutch|wow|जीत|वाह",w["w"],re.I)
                        size=100+min(12,amount+(3 if amount and strong else 0))
                        t = ("{\\c" + hl + f"\\fscx{size}\\fscy{size}\\t(0,110,\\fscx100\\fscy100)}}" + t +
                             "{\\c" + primary + "\\fscx100\\fscy100}")
                    else:
                        t = "{\\c" + hl + "}" + t + "{\\c" + primary + "}"
                toks.append(t)
                idx += 1
            out_lines.append(" ".join(toks))
        return "\\N".join(out_lines)

    if style.get("hook_text"):
        y=int(height*style.get("hook_position",.73 if style["position_y"]<38 else .15))
        hook=_esc(style["hook_text"])
        hfs=min(fs,int(width*1.1/max(1,len(hook))))
        lines.append(f"Dialogue: 2,0:00:00.00,0:00:02.60,Cap,,0,0,0,,{{\\pos({width//2},{y})\\fs{hfs}\\fad(80,200)}}{hook}")
    if style.get("enabled", True):
        for p in pages:
            flat = [w for ln in p["lines"] for w in ln]
            if not flat:
                continue
            if anim in ("highlight", "pop", "word"):
                # one event per word so the current word is highlighted exactly in time
                for k, w in enumerate(flat):
                    st = p["start"] if k == 0 else w["s"]
                    en = flat[k + 1]["s"] if k + 1 < len(flat) else p["end"]
                    if en <= st:
                        continue
                    txt = render(p, reveal=k) if anim == "word" else render(p, active=k)
                    lines.append(f"Dialogue: 0,{_ts(st)},{_ts(en)},Cap,,0,0,0,,{{{pos}}}{txt}")
            elif anim == "karaoke":
                parts, idx = [], 0
                cursor = p["start"]
                for ln in p["lines"]:
                    toks = []
                    for w in ln:
                        lead = max(0, int(round((w["s"] - cursor) * 100)))
                        dur = max(1, int(round((w["e"] - w["s"]) * 100)))
                        toks.append((f"{{\\k{lead}}}" if lead else "") + f"{{\\kf{dur}}}{_esc(w['w'])}")
                        cursor = w["e"]
                        idx += 1
                    parts.append(" ".join(toks))
                lines.append(f"Dialogue: 0,{_ts(p['start'])},{_ts(p['end'])},Cap,,0,0,0,,{{{pos}}}" + "\\N".join(parts))
            else:
                fade = "\\fad(120,120)" if anim == "fade" else ""
                lines.append(f"Dialogue: 0,{_ts(p['start'])},{_ts(p['end'])},Cap,,0,0,0,,{{{pos}{fade}}}{render(p)}")
    if watermark and watermark.get("text"):
        lines.append(f"Dialogue: 1,{_ts(0)},{_ts(36000)},Mark,,0,0,0,,{_esc(watermark['text'])}")
    return "\n".join(lines) + "\n"


def apply_text_edits(words: list[dict], segments: list[dict]) -> list[dict]:
    """Rebuild a word list from edited transcript segments.

    Each segment = {start, end, text} (absolute seconds). If the number of words is
    unchanged, original timings are kept word-for-word; otherwise timings are
    redistributed across the segment proportionally to word length.
    """
    out: list[dict] = []
    for seg in segments:
        st, en = float(seg["start"]), float(seg["end"])
        if en <= st:
            continue
        orig = [w for w in words if st - 0.01 <= (w["s"] + w["e"]) / 2 <= en + 0.01]
        toks = seg.get("text", "").split()
        if not toks:
            continue
        if len(toks) == len(orig) and orig:
            o0, o1 = orig[0]["s"], orig[-1]["e"]
            span = max(0.01, o1 - o0)
            for t, w in zip(toks, orig):
                s = st + (w["s"] - o0) / span * (en - st)
                e = st + (w["e"] - o0) / span * (en - st)
                out.append({"s": round(s, 3), "e": round(e, 3), "w": " " + t, "p": w.get("p", 1.0)})
        else:
            weights = [len(t) + 2 for t in toks]
            total = sum(weights)
            cur = st
            for t, wt in zip(toks, weights):
                d = (en - st) * wt / total
                out.append({"s": round(cur, 3), "e": round(cur + d * 0.92, 3), "w": " " + t, "p": 1.0})
                cur += d
    return out


def segments_from_words(words: list[dict], max_gap: float = 0.9, max_len: float = 8.0) -> list[dict]:
    """Group words into editable transcript segments (sentence-like)."""
    segs: list[dict] = []
    cur: list[dict] = []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > max_gap or w["e"] - cur[0]["s"] > max_len):
            segs.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?…।॥]$", w["w"].strip()) and len(cur) > 2:
            segs.append(cur)
            cur = []
    if cur:
        segs.append(cur)
    return [{"start": s[0]["s"], "end": s[-1]["e"], "text": "".join(x["w"] for x in s).strip()} for s in segs]
