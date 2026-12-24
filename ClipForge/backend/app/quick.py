"""Validated Quick Clip inputs and local source reuse for Autopilot."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import db
from .config import DATA_DIR, PROJECTS_DIR
from .pipeline import importer


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    count: int = Field(default=5, ge=1, le=5)
    min_duration: int = Field(default=20, ge=10, le=117)
    max_duration: int = Field(default=60, ge=13, le=120)
    category: Literal["auto", "gaming", "podcast", "interview", "vlog", "comedy", "educational",
                      "reaction", "motivation", "storytelling"] = "auto"
    aspect: Literal["9:16", "1:1", "16:9"] = "9:16"
    resolution: Literal["1080", "720"] = "1080"
    preset: Literal["viral_bold", "hindi_bold", "karaoke", "bold_highlight", "gaming", "podcast", "cinematic", "clean_white", "minimal", "off"] = "viral_bold"
    language: Literal["auto", "en", "hi", "hinglish"] = "auto"
    position: Literal["top", "middle", "bottom"] = "bottom"
    smart_crop: bool = True
    tracking: bool = True
    silence: bool = True
    device: Literal["auto", "cpu", "gpu"] = "auto"
    output: str = Field(default="", max_length=165)
    quality: Literal["high", "balanced", "small"] = "high"

    intelligence: Literal["auto", "rules", "cloud"] = "auto"
    local_model: Literal["qwen3", "ollama"] = "qwen3"
    profile: Literal["fast", "balanced", "quality"] = "balanced"
    caption_script: Literal["original", "roman"] = "original"
    vocabulary: str = Field(default="", max_length=1800)
    corrections: bool = True
    smart_edit: bool = True
    smart_zoom: bool = True
    skip_fillers: bool = False
    noise_reduction: bool = False
    hook_overlay: bool = False
    metadata: bool = True
    animation_strength: int = Field(default=8, ge=0, le=12)
    font_size: int = Field(default=0, ge=0, le=104)
    text_color: str = Field(default="", pattern=r"^(?:#[a-fA-F0-9]{6})?$")
    highlight_color: str = Field(default="", pattern=r"^(?:#[a-fA-F0-9]{6})?$")
    emphasis: bool = True
    weights: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_options(self):
        if self.weights:
            from .pipeline.rank import WEIGHTS
            if set(self.weights) != set(WEIGHTS) or min(self.weights.values()) < 0 or sum(self.weights.values()) != 100:
                raise ValueError("Ranking weights must cover all nine signals and add up to 100.")
        if self.font_size and self.font_size < 48:
            raise ValueError("Choose size 48 to 104 or 0 for the preset.")
        if self.max_duration < self.min_duration + 3:
            raise ValueError("Maximum duration must be at least 3 seconds above the minimum.")
        if self.output:
            p = Path(self.output)
            if (not p.is_absolute() or self.output.startswith(("\\", "//")) or ".." in p.parts
                    or (os.name == "nt" and (not re.fullmatch("[A-Za-z]:", p.drive)
                        or re.search(r'[<>:"|?*\x00-\x1f]', self.output[2:])))):
                raise ValueError("Choose an absolute local folder, for example D:\\Videos.")
            p = p.resolve()
            if p.is_file() or not p.anchor or not Path(p.anchor).exists():
                raise ValueError("Choose a folder on a connected drive.")
            self.output = str(p)
        return self


def youtube(url: str) -> tuple[str, str]:
    error = "Paste a single YouTube video link, such as youtube.com/watch?v=… or youtu.be/…"
    url = url.strip()
    if not url or len(url) > 2048 or re.search(r"[\s\\\x00-\x1f]", url):
        raise ValueError(error)
    u = urlsplit(url if "://" in url else "https://" + url)
    host = u.netloc.lower()
    vid = ""
    path = u.path.rstrip("/")
    if host == "youtu.be":
        vid = path[1:]
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        if path == "/watch":
            keys = parse_qs(u.query, keep_blank_values=True).get("v", [])
            if len(keys) == 1:
                vid = keys[0]
        elif path.startswith("/shorts/"):
            vid = path[8:]
    if u.scheme not in ("http", "https") or not re.fullmatch("[A-Za-z0-9_-]{11}", vid):
        raise ValueError(error)
    return "https://www.youtube.com/watch?v=" + vid, vid


def video_id(source: str) -> str | None:
    try:
        return youtube(source)[1]
    except ValueError:
        return None


def cached(vid: str) -> dict | None:
    fallback = None
    # Only reuse a completed download inside the owning project's folder.
    for p in db.query("projects", "source_url IS NOT NULL AND media_path IS NOT NULL", order="created_at DESC"):
        if video_id(p["source_url"]) != vid:
            continue
        f = Path(p["media_path"])
        if (f.is_file() and f.resolve().parent == (PROJECTS_DIR / p["id"]).resolve()
                and p.get("file_size") == f.stat().st_size):
            if p["status"]=="ready":
                return p
            fallback=fallback or p
    return fallback


_cache: dict[str, tuple[float, dict]] = {}
_locks = [threading.Lock() for _ in range(16)]


def inspect(source: str) -> dict:
    url, vid = youtube(source)
    p = cached(vid)
    if p:
        return {**p["meta"], "title": p["meta"].get("title") or p["name"], "duration": p["duration"],
                "url": url, "video_id": vid, "cached": True, "max_height": p["height"]}
    with _locks[hash(vid) % len(_locks)]:
        stamp, meta = _cache.get(vid, (0, {}))
        if not meta or time.monotonic() - stamp > 180:
            meta = {**importer.inspect(url), "url": url, "video_id": vid}
            if len(_cache) > 64:
                _cache.pop(next(iter(_cache)), None)
            _cache[vid] = time.monotonic(), meta
        return meta


def check_storage(opts: Options, seconds: float = 0) -> None:
    root = Path(opts.output) if opts.output else Path.home() / "Videos" / "Clipped Videos"
    root.mkdir(parents=True, exist_ok=True)
    # Reserve room for audio, source, proxy and at least one render.
    for directory, required in [(DATA_DIR, 700_000_000 + seconds * 900_000), (root, 400_000_000)]:
        if shutil.disk_usage(directory).free < required:
            raise ValueError(f"Low disk space on {directory.anchor} Free at least {required / 1e9:.1f} GB and retry.")


def cache_key(source: Path):
    import hashlib
    from . import settings_store
    from .pipeline.transcribe import _resolve
    from .config import MODELS_DIR
    model, _, _ = _resolve(settings_store.load()["transcription"])
    file = MODELS_DIR / model / "model.bin"
    if not file.is_file() and model=="small" and os.getenv("CLIPSCOUT_SPEECH"):
        file=Path(os.environ["CLIPSCOUT_SPEECH"])/"model.bin"
    with source.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    return f"scout5.2:{sha}:{model}:{file.stat().st_mtime_ns if file.is_file() else 0}"


def reuse(vid: str, dest: Path, values: dict, opts: Options | None = None) -> bool:
    p = cached(vid)
    if not p:
        return False
    src = Path(p["media_path"])
    target = dest / ("source" + src.suffix)
    try:
        os.link(src, target)
    except OSError:
        shutil.copy2(src, target)
    values.update(source_path=str(target), media_path=str(target))
    if opts and p["status"]=="ready" and p["analysis"].get("cache_key") and p["analysis"].get("cache_key")==cache_key(src):
        old=p["settings"].get("quick") or {}
        from . import settings_store
        signature=settings_store.load()["transcription"]
        names=["audio.wav","audio.npz","proxy.mp4"]
        if old.get("profile","balanced")==opts.profile:
            if "timeline" in p["analysis"].get("faces",{}):
                names.extend(["faces.json","visual.npz"])
            if (old.get("language","auto")==opts.language and p["analysis"].get("asr_options")==signature):
                names.extend(["transcript.json","reviews.json"])
        for name in names:
            file=src.parent/name
            if file.is_file() and not file.is_symlink():
                if file.suffix==".json":
                    try:
                        json.loads(file.read_text(encoding="utf8"))
                    except ValueError:
                        continue
                shutil.copyfile(file,dest/name)
    return True
