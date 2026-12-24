"""URL import via yt-dlp (YouTube, Twitch VODs and other supported sites).

Respecting platform rules:
  * no cookies / logins are used, so private, members-only or age-gated media
    that requires authentication is not accessed;
  * DRM-protected formats are refused (yt-dlp does not decrypt DRM);
  * live broadcasts in progress are refused — only finished recordings/VODs.
Users are responsible for only importing media they own or are authorized to use.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .. import hardware
from ..jobs import Cancelled, JobContext

URL_RX = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.I)


class ImportRefused(RuntimeError):
    pass


def _ydl(opts: dict[str, Any]):
    import yt_dlp
    base = {"quiet": True, "noprogress": True, "no_warnings": True, "noplaylist": True, "skip_download": True,
            "socket_timeout": 20, "cachedir": False}
    ff = hardware.ffmpeg_bin()
    if ff:
        base["ffmpeg_location"] = str(Path(ff).parent)
    base.update(opts)
    return yt_dlp.YoutubeDL(base)


def validate_url(url: str) -> str:
    url = (url or "").strip()
    if not URL_RX.match(url):
        raise ImportRefused("That doesn't look like a valid http(s) URL.")
    try:
        parts = urlsplit(url)
        if not parts.hostname or parts.username is not None or parts.password is not None:
            raise ImportRefused("Use a public video link without embedded credentials.")
    except ValueError as exc:
        raise ImportRefused("Malformed video link.") from exc
    return url


def inspect(url: str) -> dict:
    import yt_dlp
    url = validate_url(url)
    try:
        with _ydl({}) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")
        raise ImportRefused(f"Could not read this URL: {msg[:400]}") from e
    if info.get("availability") in {"private", "subscriber_only", "premium_only", "needs_auth"} or (info.get("age_limit") or 0) >= 18:
        raise ImportRefused("This source requires permission or age verification. Use an authorized local file.")
    if info.get("_type") == "playlist":
        raise ImportRefused("Playlists are not supported — paste a link to a single video.")
    live = info.get("live_status")
    if info.get("is_live") or live in ("is_live", "is_upcoming"):
        raise ImportRefused("This stream is live or upcoming. Import it after it has finished and the "
                            "recording (VOD) is available.")
    formats = info.get("formats") or []
    if formats and all(f.get("has_drm") for f in formats):
        raise ImportRefused("This video is DRM-protected and cannot be imported.")
    thumbs = info.get("thumbnails") or []
    thumb = info.get("thumbnail") or (thumbs[-1]["url"] if thumbs else None)
    best_h = max((f.get("height") or 0 for f in formats if f.get("vcodec") not in (None, "none")), default=0)
    return {
        "url": info.get("webpage_url") or url,
        "title": info.get("title") or "Untitled",
        "duration": info.get("duration"),
        "thumbnail": thumb,
        "uploader": info.get("uploader") or info.get("channel"),
        "source": info.get("extractor_key") or info.get("extractor"),
        "was_live": live == "was_live",
        "max_height": best_h or None,
        "upload_date": info.get("upload_date"),
        "view_count": info.get("view_count"),
        "categories": info.get("categories") or [],
        "tags": (info.get("tags") or [])[:30],
    }


def download(ctx: JobContext, url: str, dest_dir: Path, on_progress, max_height: int = 1080) -> tuple[Path, dict]:
    import yt_dlp
    url = validate_url(url)
    dest_dir.mkdir(parents=True, exist_ok=True)
    state = {"files": 0, "current": None}

    def hook(d: dict) -> None:
        if ctx.cancelled:
            raise Cancelled()
        fn = d.get("filename")
        if fn != state["current"]:
            state["current"] = fn
            state["files"] += 1
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            speed = d.get("speed")
            part = f"stream {state['files']}"
            if total:
                frac = done / total
                # video stream first (~85% of bytes), then audio
                overall = frac * 0.85 if state["files"] <= 1 else 0.85 + 0.15 * frac
                on_progress(min(0.99, overall))
                ctx.op(f"Downloading {part}: {done / 1e6:.0f} / {total / 1e6:.0f} MB"
                       + (f" · {speed / 1e6:.1f} MB/s" if speed else ""))
            else:
                ctx.op(f"Downloading {part}: {done / 1e6:.0f} MB")
        elif d.get("status") == "finished":
            ctx.log(f"Downloaded {Path(fn or '').name}")

    opts = {
        "skip_download": False,
        "format": f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "source.%(ext)s"),
        "progress_hooks": [hook],
        "allow_unplayable_formats": False,
        "retries": 5,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 8,
    }
    try:
        with _ydl(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = Path(ydl.prepare_filename(info))
    except yt_dlp.utils.DownloadError as e:
        if ctx.cancelled:
            raise Cancelled() from e
        msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).replace("ERROR: ", "")
        raise RuntimeError(f"Download failed: {msg[:500]}") from e
    if not path.exists():
        cands = sorted(dest_dir.glob("source.*"), key=lambda p: p.stat().st_size, reverse=True)
        cands = [c for c in cands if c.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
        if not cands:
            raise RuntimeError("Download finished but the output file was not found.")
        path = cands[0]
    meta = {"title": info.get("title"), "uploader": info.get("uploader") or info.get("channel"),
            "source": info.get("extractor_key"), "webpage_url": info.get("webpage_url"),
            "was_live": info.get("live_status") == "was_live"}
    return path, meta
