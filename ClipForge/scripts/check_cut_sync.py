"""Exercise the real silence-cut filters on speech with known edit points.

The QA speech fixture already exists locally. The forced edits stress timestamp
alignment, not automatic silence detection. The source is never modified.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from autoclip import qc_clip
from verify_run import HOME, sync


def check_frames(source, output, frames):
    # A seek can leave the first eligible frame at PTS 1. Don't let the rawvideo
    # muxer manufacture a duplicate at PTS 0 in the comparison stream.
    def decode(path, seek):
        args = ["-ss", "20"] if seek else []
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-xerror", "-threads", "3", *args, "-i", path, "-t", "56",
            "-vf", "scale=480:270,fps=29.97,scale=96:54,format=gray", "-an",
            "-pix_fmt", "gray", "-fps_mode", "passthrough", "-f", "rawvideo", "-",
        ])
        return np.frombuffer(raw, dtype=np.uint8).reshape((-1, 54, 96))

    original, edited = decode(source, True), decode(output, False)
    keep = np.ones(len(original), dtype=bool)
    for start in frames:
        keep[start:start + 50] = False
    expected = original[keep]
    assert len(expected) == len(edited), (len(expected), len(edited))
    error = np.abs(expected.astype(np.int16) - edited).mean(axis=(1, 2))
    assert error.max() < 6, (error.argmax(), error.max())
    print("Retained frames", len(edited), "maximum mean grayscale error", round(float(error.max()), 3))


def main():
    src = HOME / "QA Desktop टेस्ट/data/projects/b1b46a265895/source.mp4"
    assert src.is_file(), "The authorized desktop QA recording is required."
    tmp = Path(tempfile.mkdtemp(prefix="AV कट ", dir=HOME))
    os.environ["CLIPFORGE_DATA_DIR"] = str(tmp / "data")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from app.pipeline.timeline import Timeline

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", *args], check=True)

    fps = 29.97
    frames = (103, 222, 376, 498, 631, 834, 948, 1077, 1251, 1459)
    timeline = Timeline(56, [(f / fps, (f + 50) / fps) for f in frames])
    video, audio = timeline.cut_filters(fps)
    duration = timeline.output(56)
    out = tmp / "नमस्ते 🎬.mp4"
    print(tmp, flush=True)
    run("-ss", "20", "-i", src, "-t", str(duration), "-vf", "scale=480:270," + video,
        "-af", audio + ",loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "19", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", out)
    clean = qc_clip(out, duration, tmp / "जाँच.jpg", (480, 270))
    assert clean["ok"], clean
    check_frames(src, out, frames)
    lags = []
    for span in timeline.segments():
        lo, hi = span["output"]
        assert hi - lo > 2.05
        lag, corr = sync(src, out, 20 + span["source"][0] - lo, lo + .025)
        print("At", round(lo, 3), "seconds, offset", lag, "ms, correlation", corr)
        lags.append(abs(lag))
    assert len(lags) == 11 and max(lags) < 1, lags
    delayed = tmp / "late.mp4"
    run("-i", out, "-itsoffset", "0.165", "-i", out, "-c", "copy", "-map", "0:v", "-map", "1:a", delayed)
    rejected = qc_clip(delayed, duration, tmp / "delay.jpg", (480, 270))
    assert not rejected["ok"] and any("start mismatch" in s for s in rejected["issues"]), rejected
    broken = tmp / "अधूरा.mp4"
    with out.open("rb") as f:
        broken.write_bytes(f.read(out.stat().st_size // 2))
    rejected = qc_clip(broken, duration, tmp / "short.jpg", (480, 270))
    assert not rejected["ok"] and any("decode errors" in s for s in rejected["issues"]), rejected
    print("Aligned playback verified. Delayed and truncated exports rejected.")


if __name__ == "__main__":
    main()
