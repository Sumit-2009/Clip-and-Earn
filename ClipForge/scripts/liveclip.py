"""ClipForge Live: clip a YouTube livestream while it is still running.

    python scripts/liveclip.py <live-url> [--backfill all|<minutes>|none] [--chunk-minutes 15]
    python scripts/liveclip.py retitle <video-id> edits.json     (update titles/metadata, or reject clips)

How it works
  * YouTube serves every 2-second piece of a live stream by sequence number (and keeps the pieces from
    the start of the stream), so any time range can be fetched directly and in parallel.
  * The stream is cut into chunks (default 15 min, +60 s overlap so moments on a boundary are not lost).
    Already-streamed chunks are backfilled; new chunks are fetched as soon as they have fully aired.
  * Each chunk becomes a ClipForge project (Gaming Mode etc. as usual), its clips are exported, quality
    checked and added to ONE folder per stream, numbered continuously, with stream timestamps.
  * Runs until the stream ends, then finishes the last partial chunk and writes the final report.
  * Resumable: rerunning the same URL skips chunks that are already done.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autoclip as ac  # noqa: E402

LIVE_DIR = ac.DATA_DIR / "live"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36"}
log = ac.log


# ------------------------------------------------------------------------------------ stream
class Stream:
    """Live HLS access by sequence number (video-only + audio-only playlists)."""

    def __init__(self, url: str, max_height: int = 1080):
        self.url = url
        self.max_height = max_height
        self.info: dict = {}
        self.vtpl = self.atpl = None  # segment URL templates with {sq}
        self.vpl = self.apl = None  # playlist URLs
        self.seg = 2.0
        self.head = -1
        self.ended = False
        self.refreshed_at = 0.0
        self.lock = threading.Lock()

    def refresh(self) -> None:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True}) as ydl:
            info = ydl.extract_info(self.url, download=False)
        self.info = info
        status = info.get("live_status")
        if status != "is_live":
            self.ended = status in ("was_live", "post_live", "not_live")
            if status == "is_upcoming":
                raise RuntimeError("The stream has not started yet.")
            return
        fm = [f for f in info.get("formats") or [] if str(f.get("protocol", "")).startswith("m3u8")]
        vids = [f for f in fm if f.get("vcodec") not in (None, "none") and (f.get("height") or 0) <= self.max_height]
        # live audio-only HLS formats report vcodec "none" and often no acodec at all
        auds = [f for f in fm if f.get("vcodec") in (None, "none") and f.get("acodec") != "none"
                and not f.get("height")]
        if not vids or not auds:
            raise RuntimeError("No usable live HLS formats (video+audio) found for this stream.")
        v = max(vids, key=lambda f: (f.get("height") or 0, f.get("fps") or 0, f.get("tbr") or 0))
        a = max(auds, key=lambda f: (f.get("abr") or f.get("tbr") or 0, str(f.get("format_id"))))
        with self.lock:
            self.vpl, self.apl = v["url"], a["url"]
            self.vfmt = f"{v.get('format_id')} {v.get('height')}p{v.get('fps') or ''} + {a.get('format_id')}"
        self.poll()
        self.refreshed_at = time.time()

    def _playlist(self, url: str) -> tuple[int, list[str], float, bool]:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8", "replace")
        seq = int(re.search(r"#EXT-X-MEDIA-SEQUENCE:(\d+)", text).group(1))
        segs = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
        durs = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text)]
        return seq, segs, (durs[0] if durs else 2.0), "#EXT-X-ENDLIST" in text

    def poll(self) -> int:
        """Update the newest available sequence number; returns it."""
        vseq, vsegs, dur, vend = self._playlist(self.vpl)
        aseq, asegs, _, _ = self._playlist(self.apl)
        if not vsegs or not asegs:
            raise RuntimeError("Empty live playlist")
        tpl = lambda s: re.sub(r"/sq/\d+/", "/sq/{sq}/", s)  # noqa: E731
        with self.lock:
            self.vtpl, self.atpl, self.seg = tpl(vsegs[0]), tpl(asegs[0]), dur
            self.head = min(vseq + len(vsegs) - 1, aseq + len(asegs) - 1)
            if vend:
                self.ended = True
        return self.head

    def fetch(self, kind: str, sq: int, tries: int = 4) -> bytes | None:
        for k in range(tries):
            tpl = self.vtpl if kind == "v" else self.atpl
            try:
                req = urllib.request.Request(tpl.format(sq=sq), headers=UA)
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code in (403, 410) and k == tries - 2 and not self.ended:
                    try:
                        self.refresh()  # signed URLs expire after a few hours
                    except Exception:  # noqa: BLE001
                        pass
                elif e.code == 404 and k >= 1:
                    return None
            except Exception:  # noqa: BLE001 - network hiccup
                pass
            time.sleep(1 + 2 * k)
        return None

    def earliest(self, guess: int) -> int:
        """First sequence number YouTube still serves (usually 0)."""
        if self.fetch("v", guess, 2) is not None:
            return guess
        lo, hi = guess, self.head
        while lo < hi:
            mid = (lo + hi) // 2
            if self.fetch("v", mid, 2) is not None:
                hi = mid
            else:
                lo = mid + 1
        return lo


def download_range(st: Stream, sq0: int, sq1: int, out: Path) -> dict:
    """Fetch segments [sq0, sq1) for video and audio in parallel and mux them into one MP4."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vts, ats = out.with_suffix(".v.ts"), out.with_suffix(".a.ts")
    missing = {"v": 0, "a": 0}
    with cf.ThreadPoolExecutor(max_workers=16) as pool:
        for kind, path in (("v", vts), ("a", ats)):
            with path.open("wb") as f:
                for data in pool.map(lambda s, k=kind: st.fetch(k, s), range(sq0, sq1)):
                    if data is None:
                        missing[kind] += 1
                    else:
                        f.write(data)
    n = sq1 - sq0
    if max(missing.values()) > max(2, 0.03 * n):
        raise RuntimeError(f"{max(missing.values())}/{n} segments unavailable")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(vts), "-i", str(ats),
                        "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", str(out)],
                       capture_output=True, text=True, errors="replace", creationflags=ac.NO_WINDOW)
    vts.unlink(missing_ok=True)
    ats.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"mux failed: {r.stderr[-300:]}")
    return {"missing": missing, "size": out.stat().st_size}


# ------------------------------------------------------------------------------------- live job
class LiveJob:
    def __init__(self, args):
        self.args = args
        self.stream = Stream(args.url, args.max_height or 1080)
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.ready: queue.PriorityQueue = queue.PriorityQueue()

    # -- state ----------------------------------------------------------------------------
    def _apply_overlay(self) -> None:
        """Re-apply reviewed edits written by `liveclip.py retitle` (so a running job never undoes them)."""
        f = self.dir / "edits_overlay.json"
        try:
            mt = f.stat().st_mtime
        except OSError:
            return
        if mt == getattr(self, "_overlay_mtime", None):
            return
        self._overlay_mtime = mt
        apply_edits_to_state(self.state, json.loads(f.read_text(encoding="utf-8")), Path(self.state["out_dir"]))

    def save(self) -> None:
        with self.lock:
            self._apply_overlay()
            self.state["updated_at"] = time.time()
            self.state_path.write_text(json.dumps(self.state, indent=1, ensure_ascii=False), encoding="utf-8")

    def setup(self) -> None:
        log("Reading stream information")
        self.stream.refresh()
        info = self.stream.info
        if self.stream.ended and not self.stream.vpl:
            raise SystemExit("This stream has already ended - use autoclip.py with the recording instead.")
        self.vid = info["id"]
        self.dir = LIVE_DIR / self.vid
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        prev = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {}
        title = info.get("title") or self.vid
        title = re.sub(r"\s+\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", "", title)  # yt-dlp appends the date for live
        out_root = Path(self.args.out) if self.args.out else ac.DEFAULT_OUT
        self.state = {"url": self.args.url, "video_id": self.vid, "title": title, "channel": info.get("channel"),
                      "stream_started": info.get("release_timestamp"), "started_at": time.time(),
                      "out_dir": str(out_root / ac.safe_folder_name(title)), "chunk_seconds": self.args.chunk_minutes * 60,
                      "overlap_seconds": self.args.overlap, "done_chunks": [], "failed_chunks": {}, "clips": [],
                      "next_num": 1, "ended": False, **{k: v for k, v in prev.items() if k not in ("ended",)}}
        self.folder = Path(self.state["out_dir"])
        (self.folder / "metadata").mkdir(parents=True, exist_ok=True)
        (self.folder / "thumbnails").mkdir(parents=True, exist_ok=True)
        meta = {"title": title, "duration": self.state["chunk_seconds"], "tags": info.get("tags") or [],
                "categories": info.get("categories") or []}
        ns = argparse.Namespace(gaming=self.args.gaming, style=self.args.style, count=None, language=self.args.language,
                                max_height=self.args.max_height or 1080)
        self.settings = ac.choose_settings(meta, ns)
        per_chunk = self.args.count_per_hour * self.state["chunk_seconds"] / 3600
        self.settings["clip_count"] = max(2, round(per_chunk))
        self.settings["fast_visual"] = True  # 2-s keyframes are plenty for motion/scene signals
        self.save()
        s = self.stream
        self.C = max(1, round(self.state["chunk_seconds"] / s.seg))
        self.O = max(0, round(self.args.overlap / s.seg))
        log(f"Stream: {title} | {info.get('channel')} | live for {ac.hms((s.head + 1) * s.seg)} | {s.vfmt}")
        log(f"Settings: style={self.settings['style']} gaming={self.settings['gaming_mode']} "
            f"{self.settings['clip_count']} clips per {self.args.chunk_minutes}-min chunk | output {self.folder}")
        bf = self.args.backfill
        live_k = s.head // self.C  # chunk in progress right now
        if bf == "none":
            k0 = live_k
        elif bf == "all":
            k0 = 0
        else:
            k0 = max(0, (s.head - round(float(bf) * 60 / s.seg)) // self.C)
        first_sq = s.earliest(k0 * self.C)
        if first_sq > k0 * self.C:
            log(f"YouTube only keeps the stream from {ac.hms(first_sq * s.seg)} on - backfilling from there")
            k0 = -(-first_sq // self.C)
        self.k0, self.first_sq = k0, first_sq
        self.next_k = k0
        self.live_from_k = live_k
        if k0 < live_k:
            log(f"Backfilling {live_k - k0} already-streamed chunks ({ac.hms(k0 * self.C * s.seg)} - "
                f"{ac.hms(live_k * self.C * s.seg)}), then following the live stream")

    # -- scheduling -------------------------------------------------------------------------
    def chunk_range(self, k: int, last: bool = False) -> tuple[int, int, int]:
        """(download start sq incl. overlap, chunk start sq, end sq exclusive)."""
        a = k * self.C
        b = (self.stream.head + 1) if last else (k + 1) * self.C
        return max(self.first_sq, a - (self.O if k > self.k0 else 0)), a, b

    def scheduler(self) -> None:
        """Queue every chunk once it has fully aired; live chunks jump ahead of the backfill."""
        last_refresh = time.time()
        while not self.stop.is_set():
            s = self.stream
            try:
                if not s.ended:
                    s.poll()
            except Exception as e:  # noqa: BLE001
                log(f"Playlist poll failed ({str(e)[:120]}) - refreshing stream info")
                try:
                    s.refresh()
                except Exception as e2:  # noqa: BLE001
                    log(f"Refresh failed: {str(e2)[:160]}")
            if time.time() - last_refresh > 1800 and not s.ended:
                try:
                    s.refresh()
                    last_refresh = time.time()
                except Exception:  # noqa: BLE001
                    pass
            while not self.stop.is_set():
                k = self.next_k
                complete = (k + 1) * self.C - 1 <= s.head
                if complete:
                    if k not in self.state["done_chunks"]:
                        prio = 0 if k >= self.live_from_k else 1
                        self.ready.put((prio, k, False))
                    self.next_k += 1
                    continue
                if s.ended:
                    if k * self.C <= s.head and k not in self.state["done_chunks"]:
                        self.ready.put((0, k, True))
                    self.ready.put((9, 10 ** 9, False))  # sentinel: nothing more will come
                    log(f"STREAM ENDED at {ac.hms((s.head + 1) * s.seg)} - finishing the remaining chunks")
                    with self.lock:
                        self.state["ended"] = True
                        self.state["stream_length"] = (s.head + 1) * s.seg
                    return
                break
            self.stop.wait(30)

    # -- processing -------------------------------------------------------------------------
    def process_chunk(self, k: int, last: bool) -> None:
        s = self.stream
        dl0, a, b = self.chunk_range(k, last)
        if b - a < max(10, round(60 / s.seg)):
            log(f"chunk {k}: only {ac.hms((b - a) * s.seg)} left - too short to clip, skipping")
            self.mark_done(k)
            return
        t_a, t_b = a * s.seg, b * s.seg
        offset = dl0 * s.seg
        name = f"chunk_{k:04d}.mp4"
        path = self.dir / name
        t0 = time.time()
        if not path.exists():
            log(f"chunk {k} [{ac.hms(t_a)} - {ac.hms(t_b)}]: downloading")
            path_part = self.dir / f"{name}.part.mp4"
            info = download_range(s, dl0, b, path_part)
            path_part.replace(path)
            log(f"chunk {k}: downloaded {info['size'] / 1e6:.0f} MB in {time.time() - t0:.0f}s"
                + (f" (missing segments {info['missing']})" if any(info["missing"].values()) else ""))
        _, proj = ac.api("POST", "/projects", {
            "source": {"type": "path", "path": str(path), "copy": False}, "source_type": "livestream",
            "settings": self.settings, "skip_previews": True,
            "name": f"{self.state['title'][:120]} [LIVE {ac.hms(t_a)}-{ac.hms(t_b)}]"})
        j = ac.wait_job(proj["job"]["id"], f"chunk {k} analysis", every=120)
        if j["status"] != "completed":
            raise RuntimeError(f"analysis {j['status']}: {(j.get('error') or '').splitlines()[0][:200] if j.get('error') else ''}")
        _, p = ac.api("GET", f"/projects/{proj['id']}")
        clips = sorted([c for c in p["clips"] if c["status"] != "rejected"], key=lambda c: -c["score"])
        overlap_s = (a - dl0) * s.seg
        items = []
        with self.lock:
            taken = [(c["source_start_seconds"], c["source_end_seconds"]) for c in self.state["clips"]]
            for c in clips:
                if c["end"] <= overlap_s + 2:
                    continue  # lies in the overlap, which belongs to the previous chunk
                ca, cb = offset + c["start"], offset + c["end"]
                if any(min(cb, y) - max(ca, x) > 0.5 * min(cb - ca, y - x) for x, y in taken):
                    continue  # same moment already delivered from the neighbouring chunk
                taken.append((ca, cb))
                items.append((self.state["next_num"], c))
                self.state["next_num"] += 1
        self.save()
        log(f"chunk {k}: {len(items)} new clips (analysis {time.time() - t0:.0f}s) - exporting")
        url_base = f"https://youtu.be/{self.vid}"

        def on_ready(i: int, r: dict) -> None:
            if not r["qc"]["ok"]:
                with self.lock:
                    self.state.setdefault("qc_failed", []).append({"num": i, "issues": r["qc"]["issues"]})
                self.save()
                return
            m = ac.clip_record(i, r["clip"], r["qc"], offset, f"{url_base}?t={int(offset + r['clip']['start'])}")
            m["chunk"] = k
            ac.write_clip_files(self.folder, m)
            with self.lock:
                self.state["clips"].append(m)
            self.save()
            self.write_report()

        ac.render_and_check(items, self.folder, ac.export_options(self.args.quality), on_ready,
                            label=lambda c: f"[{ac.hms(offset + c['start'])}] {c['title']}")
        self.mark_done(k)
        if self.args.delete_chunks or shutil.disk_usage(self.dir).free < 20e9:
            path.unlink(missing_ok=True)

    def mark_done(self, k: int) -> None:
        with self.lock:
            if k not in self.state["done_chunks"]:
                self.state["done_chunks"].append(k)
            self.state["failed_chunks"].pop(str(k), None)
        self.save()
        self.write_report()

    def worker(self) -> None:
        while not self.stop.is_set():
            try:
                prio, k, last = self.ready.get(timeout=5)
            except queue.Empty:
                continue
            if k == 10 ** 9:
                self.ready.put((prio, k, last))  # let the other workers see it too
                return
            for attempt in range(3):
                try:
                    self.process_chunk(k, last)
                    break
                except Exception as e:  # noqa: BLE001
                    log(f"chunk {k} attempt {attempt + 1} failed: {str(e)[:300]}")
                    with self.lock:
                        self.state["failed_chunks"][str(k)] = str(e)[:300]
                    self.save()
                    time.sleep(20 * (attempt + 1))

    # -- report -----------------------------------------------------------------------------
    def write_report(self) -> None:
        with self.lock:
            st = json.loads(json.dumps(self.state))
        s = self.stream
        clips = sorted(st["clips"], key=lambda m: m["source_start_seconds"])
        covered = len(st["done_chunks"]) * st["chunk_seconds"]
        status = "ENDED" if st.get("ended") else "LIVE - still being clipped"
        lines = [f"CLIP REPORT - {st['title']}", "=" * 78,
                 f"Source:            {st['url']}",
                 f"Channel:           {st.get('channel')}",
                 f"Stream status:     {status}",
                 f"Stream length:     {ac.hms(st.get('stream_length') or (s.head + 1) * s.seg)}"
                 f"  (clipped so far: ~{ac.hms(min(covered, (s.head + 1) * s.seg))} in {len(st['done_chunks'])} chunks)",
                 f"Content style:     {self.settings['style']}{' (Gaming Mode)' if self.settings['gaming_mode'] else ''}",
                 f"Clips generated:   {len(clips)}",
                 f"Processing time:   {ac.hms(time.time() - st['started_at'])} since start",
                 f"Updated:           {time.strftime('%Y-%m-%d %H:%M')}",
                 "", "Timestamps are stream time (the YouTube recording uses the same timeline).", ""]
        for m in clips:
            lines += [f"{m['file']}  [{m['source_start']} - {m['source_end']}]  {m['duration_seconds']:.0f}s  "
                      f"category: {m['category']}",
                      f"    Title:    {m['title']}",
                      f"    Hook:     {m['hook']}",
                      f"    Hashtags: {' '.join(m['hashtags'])}",
                      f"    Link:     {m['source_url']}", ""]
        for f in st.get("qc_failed", []):
            lines.append(f"clip_{f['num']:03d}  NOT DELIVERED - failed QC: {'; '.join(f['issues'])}")
        if st["failed_chunks"]:
            lines.append(f"Chunks with errors (will be retried on resume): {', '.join(st['failed_chunks'])}")
        lines += ["", "Ranking scores are an internal ordering signal, not a prediction of views."]
        (self.folder / "clip_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (self.folder / "metadata" / "all_clips.json").write_text(json.dumps(clips, indent=2, ensure_ascii=False),
                                                                 encoding="utf-8")

    # -- main -------------------------------------------------------------------------------
    def run(self) -> None:
        ac.ensure_backend()
        self.setup()
        threads = [threading.Thread(target=self.scheduler, daemon=True, name="scheduler")]
        threads += [threading.Thread(target=self.worker, daemon=True, name=f"chunk-worker-{n}")
                    for n in range(self.args.workers)]
        for t in threads:
            t.start()
        try:
            while any(t.is_alive() for t in threads[1:]):
                time.sleep(5)
        except KeyboardInterrupt:
            log("Stopping (rerun the same command to resume)")
            self.stop.set()
            return
        self.write_report()
        st = self.state
        summary = {"video_id": self.vid, "title": st["title"], "folder": str(self.folder), "clips": len(st["clips"]),
                   "stream_length": ac.hms(st.get("stream_length") or 0),
                   "total_seconds": round(time.time() - st["started_at"], 1),
                   "list": [{"file": m["file"], "title": m["title"], "duration": m["duration_seconds"],
                             "at": f"{m['source_start']}-{m['source_end']}"}
                            for m in sorted(st["clips"], key=lambda m: m["source_start_seconds"])]}
        log(f"DONE: {len(st['clips'])} clips in {self.folder}")
        print("SUMMARY_JSON " + json.dumps(summary, ensure_ascii=False), flush=True)


# ------------------------------------------------------------------------------------ retitle
def apply_edits_to_state(st: dict, edits: list[dict], folder: Path) -> int:
    """Apply review edits to a live state dict + the clip files/metadata on disk (idempotent)."""
    by_file = {m["file"]: m for m in st["clips"]}
    n = 0
    for e in edits:
        f = e.get("file") or f"clip_{int(e['num']):03d}.mp4"
        if e.get("reject"):
            m = by_file.pop(f, None)
            if m:
                st["clips"].remove(m)
                st.setdefault("rejected", []).append(f)
                n += 1
            for q in (folder / f, folder / "thumbnails" / f.replace(".mp4", ".jpg"),
                      folder / "metadata" / f.replace(".mp4", ".json"),
                      folder / "metadata" / f.replace(".mp4", "_post.txt"),
                      folder / "metadata" / "contact_sheets" / f.replace(".mp4", ".jpg")):
                q.unlink(missing_ok=True)
            continue
        m = by_file.get(f)
        if not m:
            continue
        for key in ("title", "hook", "description", "category"):
            if key in e:
                m[key] = e[key]
        if "hashtags" in e:
            m["hashtags"] = ac.norm_tags(e["hashtags"])
        if "title" in e:
            m["shorts_title"] = (e["title"] + " #shorts")[:100]
        m["reviewed"] = True
        ac.write_clip_files(folder, m)
        n += 1
    return n


def retitle(video_id: str, edits_path: str) -> None:
    """Apply reviewed titles/hooks/hashtags (metadata only, no re-render) or reject delivered clips.
    Works while a live job is running: edits go to an overlay file that the job re-applies on every save."""
    d = LIVE_DIR / video_id
    sp = d / "state.json"
    st = json.loads(sp.read_text(encoding="utf-8"))
    folder = Path(st["out_dir"])
    edits = json.loads(Path(edits_path).read_text(encoding="utf-8"))
    ov = d / "edits_overlay.json"
    overlay = json.loads(ov.read_text(encoding="utf-8")) if ov.exists() else []
    overlay += edits
    ov.write_text(json.dumps(overlay, indent=1, ensure_ascii=False), encoding="utf-8")
    clip_ids = {m["file"]: m.get("clipforge_clip_id") for m in st["clips"]}
    n = apply_edits_to_state(st, edits, folder)
    sp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    for e in edits:  # keep the ClipForge library in sync (titles visible in the UI, rejects marked)
        f = e.get("file") or f"clip_{int(e['num']):03d}.mp4"
        cid = clip_ids.get(f)
        if not cid:
            continue
        try:
            if e.get("reject"):
                ac.api("PATCH", f"/clips/{cid}", {"status": "rejected"})
            elif "title" in e:
                soc = {k: e[k] for k in ("hook", "description", "category") if k in e}
                if "hashtags" in e:
                    soc["hashtags"] = ac.norm_tags(e["hashtags"])
                ac.api("PATCH", f"/clips/{cid}", {"title": e["title"], "social": soc})
        except Exception as ex:  # noqa: BLE001
            log(f"ClipForge sync skipped for {f}: {ex}")
    log(f"Applied {n} edits ({sum(1 for e in edits if e.get('reject'))} rejects). A running live job re-applies "
        "them on its next save; clip_report.txt is refreshed then.")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "retitle":
        ac.ensure_backend()
        retitle(sys.argv[2], sys.argv[3])
        return
    ap = argparse.ArgumentParser(description="ClipForge Live - clip a running livestream")
    ap.add_argument("url")
    ap.add_argument("--backfill", default="all", help="all | none | N minutes of already-streamed video")
    ap.add_argument("--chunk-minutes", type=int, default=15)
    ap.add_argument("--overlap", type=int, default=60, help="seconds of overlap between chunks")
    ap.add_argument("--count-per-hour", type=float, default=12)
    ap.add_argument("--workers", type=int, default=2, help="chunks processed concurrently")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--gaming", dest="gaming", action="store_true", default=None)
    g.add_argument("--no-gaming", dest="gaming", action="store_false")
    ap.add_argument("--style")
    ap.add_argument("--language")
    ap.add_argument("--max-height", type=int, default=1080)
    ap.add_argument("--quality", default="high", choices=["high", "balanced", "small"])
    ap.add_argument("--out")
    ap.add_argument("--delete-chunks", action="store_true", help="delete chunk downloads after clipping")
    LiveJob(ap.parse_args()).run()


if __name__ == "__main__":
    main()
