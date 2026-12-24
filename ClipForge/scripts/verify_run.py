"""Offline checks on an actual completed local Autopilot run. No writes to source media."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
DATA = HOME / "data"
os.environ["PATH"] = str(HOME / "bin") + os.pathsep + os.environ["PATH"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get(path, headers=None):
    port = read(HOME / "services.json")["api"]
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api{path}", headers=headers or {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=120) as r:
        return r.read(), r.status, r.headers


def audio(path, start):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", f"{start:.4f}", "-t", "2",
                                   "-i", path, "-vn", "-ar", "8000", "-ac", "1", "-f", "f32le", "-"])
    return np.frombuffer(raw, dtype="<f4").astype(float)


def sync(src, clip, start, pos):
    # Align the waveform of the exported audio with the same interval on the source timeline.
    src_win, dst_win = audio(src, start + pos), audio(clip, pos)
    n = 32768
    corr = np.fft.irfft(np.fft.rfft(src_win, n) * np.fft.rfft(dst_win, n).conj(), n)
    coeff = corr.max() / (np.linalg.norm(src_win) * np.linalg.norm(dst_win) + 1e-12)
    lag = (int(corr.argmax()) + n // 2) % n - n // 2
    assert coeff > 0.45 and abs(lag) < 800, (pos, lag, coeff)
    return [round(lag / 8, 2), round(float(coeff), 3)]


def sync_windows(duration, cuts):
    """Choose whole two-second samples on retained media, never across a jump cut."""
    spans, offset, prev = [], 0.0, 0.0
    for a, b in cuts:
        assert prev <= a < b <= duration, (prev, a, b, duration)
        if a - prev >= 2.1:
            spans.append((prev - offset + .05, a - offset - 2.05, offset))
        offset += b - a
        prev = b
    if duration - prev >= 2.1:
        spans.append((prev - offset + .05, duration - offset - 2.05, offset))
    assert spans, "No uncut two-second interval for waveform comparison"
    length = duration - offset
    samples = []
    for target in (2, length / 2, length - 4):
        samples.append(min(((max(lo, min(hi, target)), delta) for lo, hi, delta in spans),
                           key=lambda pair: abs(pair[0] - target)))
    for lo, hi, delta in spans:
        if not any(d == delta for _, d in samples):
            samples.append(((lo + hi) / 2, delta))
    return sorted(set(samples))


def check_zip(z, hashes, text=None):
    expected = set(hashes) | set(text or {})
    assert len(z.infolist()) == len(expected) and set(z.namelist()) == expected, z.namelist()
    assert z.testzip() is None
    for name, digest in hashes.items():
        with z.open(name) as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest, name
    for name, title in (text or {}).items():
        assert title in z.read(name).decode("utf8"), name


def check(rid):
    run_path = "/autopilot/" + rid
    run = json.loads(get(run_path)[0])
    assert run["status"] == "completed" and run["clip_count"] > 0
    folder = Path(run["folder"])
    project = DATA / "projects" / run["summary"]["project_id"]
    source = project / "source.mp4"
    if not source.exists():
        source = Path(run["source"])
    words = [w for seg in read(project / "transcript.json")["segments"] for w in seg["words"]]
    assert words and all(0 <= w["s"] <= w["e"] for w in words)
    print("Word timestamps", len(words), "project", project.name)
    if (project / "faces.json").is_file():
        survey = read(project / "faces.json")
        print("Face survey", {key: survey.get(key) for key in ("samples", "face_ratio", "detector")})
    else:
        print("Face survey missing. Only checking render tracks and media.")
    with sqlite3.connect((DATA / "clipforge.db").as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    meta = sorted(read(folder / "metadata/all_clips.json"), key=lambda m: m["source_start_seconds"])
    assert len(meta) == run["clip_count"]
    last = 0
    hashes = {}
    for item in meta:
        start, end = item["source_start_seconds"], item["source_end_seconds"]
        assert start >= last and 19.99 <= end - start <= 60.01
        last = end
        clip = folder / item["file"]
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", clip]))
        assert "mp4" in info["format"]["format_name"].split(",")
        streams = info["streams"]
        assert len(streams) == 2
        v, a = [next(st for st in streams if st["codec_type"] == k) for k in ("video", "audio")]
        assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 1080, 1920, "yuv420p")
        assert (a["codec_name"], a["sample_rate"], a["channels"]) == ("aac", "48000", 2)
        dur = float(v["duration"])
        diff = abs(dur - float(a["duration"]))
        cuts = item.get("removed_ranges", [])
        assert diff < .1 and abs(dur - (end - start - sum(b - a for a, b in cuts))) < .1
        assert abs(float(v["start_time"]) - float(a["start_time"])) < .05
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", clip, "-f", "null", "-"], check=True)
        alignment = [sync(source, clip, start + offset, pos) for pos, offset in sync_windows(end - start, cuts)]
        tracks = list((project / "clips" / item["clipforge_clip_id"]).glob("track_*.json"))
        ratio = read(tracks[0])["face_ratio"] if tracks else None
        url = run_path + "/file?path=" + urllib.parse.quote(clip.name)
        part, code, headers = get(url, {"Range": "bytes=0-1023"})
        assert code == 206 and headers["Content-Range"] == f"bytes 0-1023/{clip.stat().st_size}"
        with clip.open("rb") as f:
            assert part == f.read(1024)
        mp4, code, headers = get(url + "&download=true")
        assert code == 200 and "attachment" in headers["Content-Disposition"]
        digest = hashlib.sha256(mp4).hexdigest()
        with clip.open("rb") as f:
            assert digest == hashlib.file_digest(f, "sha256").hexdigest() and digest not in hashes.values()
        hashes[clip.name] = digest
        print(clip.name, "H264 1080x1920 AAC", dur, "AV delta ms", round(diff*1000, 2),
              "sync [ms, correlation]", alignment, "face ratio", ratio, "SHA256", digest)
    archive, code, headers = get(run_path + "/archive")
    assert code == 200 and "attachment" in headers["Content-Disposition"]
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        check_zip(z, hashes)
    print("ZIP and all individual downloads verified", len(hashes))
    if all(item.get("analysis") for item in meta):
        name=meta[0]["file"]
        title=meta[0]["title"]
        text=Path(name).stem+".txt"
        selected, code, _=get(run_path+"/archive?metadata=true&files="+urllib.parse.quote(name))
        assert code==200
        with zipfile.ZipFile(io.BytesIO(selected)) as z:
            check_zip(z, {name: hashes[name]}, {text: title})
        print("Selected ZIP with UTF-8 post text verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    check(parser.parse_args().run_id)
