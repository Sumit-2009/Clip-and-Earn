import subprocess
import wave

import numpy as np

from app.pipeline import audio_analysis, media

from .conftest import needs_ffmpeg

SR = 16000


def write_wav(path, segments):
    """segments: list of (seconds, amplitude) — amplitude 0 = digital silence."""
    rng = np.random.default_rng(0)
    parts = [(rng.standard_normal(int(s * SR)) * a).astype(np.float32) for s, a in segments]
    pcm = (np.clip(np.concatenate(parts), -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def test_excitement_and_silence(tmp_path):
    wav = tmp_path / "a.wav"
    # 60 s normal speech level, 4 s shouting (+12 dB), 3 s silence, 20 s normal
    write_wav(wav, [(60, 0.05), (4, 0.2), (3, 0.0), (20, 0.05)])
    a = audio_analysis.analyze(wav)
    hop = audio_analysis.HOP
    loud = a["excite"][int(61 / hop):int(63 / hop)]
    normal = a["excite"][int(10 / hop):int(50 / hop)]
    assert float(np.median(loud)) > 3.0, "shouting is ~+12 dB = ~4 units above the speaker's baseline"
    assert abs(float(np.median(normal))) < 1.0
    sil = audio_analysis.silences(a)
    assert any(s <= 64.5 and e >= 66.5 for s, e in sil)
    assert float(a["excite"].min()) >= -3.0  # clamped so silence doesn't dominate averages


def test_save_load_round_trip(tmp_path):
    wav = tmp_path / "b.wav"
    write_wav(wav, [(5, 0.05)])
    a = audio_analysis.analyze(wav)
    audio_analysis.save(tmp_path / "a.npz", a)
    b = audio_analysis.load(tmp_path / "a.npz")
    assert np.allclose(a["rms_db"], b["rms_db"]) and a["floor_db"] == b["floor_db"]


def test_browser_playable_rules():
    ok = {"vcodec": "h264", "acodec": "aac", "pix_fmt": "yuv420p"}
    assert media.browser_playable(ok, "x.mp4")
    assert not media.browser_playable({**ok, "vcodec": "av1"}, "x.mp4")   # Edge needs an extension for AV1
    assert not media.browser_playable({**ok, "vcodec": "hevc"}, "x.mp4")
    assert media.browser_playable({"vcodec": "vp9", "acodec": "opus", "pix_fmt": "yuv420p"}, "x.webm")
    assert not media.browser_playable(ok, "x.mkv")


@needs_ffmpeg
def test_probe_reads_generated_video(tmp_path):
    f = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=2",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(f)], check=True)
    info = media.probe(f)
    assert (info["width"], info["height"]) == (640, 360)
    assert abs(info["fps"] - 25) < 0.01 and info["has_audio"] and abs(info["duration"] - 2) < 0.2
