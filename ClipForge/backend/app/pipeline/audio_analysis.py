"""Audio energy, silence and excitement analysis (streamed from the WAV)."""
from __future__ import annotations

import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

HOP = 0.1  # seconds per analysis frame (10 Hz)
SR = 16000


def analyze(wav_path: Path, on_progress: Callable[[float], None] | None = None,
            check: Callable[[], None] | None = None) -> dict[str, np.ndarray | float]:
    hop_n = int(SR * HOP)
    block = hop_n * 600  # one minute of audio per read
    rms_list: list[np.ndarray] = []
    peak_list: list[np.ndarray] = []
    with wave.open(str(wav_path), "rb") as w:
        total = w.getnframes()
        read = 0
        while True:
            if check:
                check()
            raw = w.readframes(block)
            if not raw:
                break
            x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            n = len(x) // hop_n
            if n == 0:
                break
            fr = x[: n * hop_n].reshape(n, hop_n)
            rms_list.append(np.sqrt(np.mean(fr * fr, axis=1) + 1e-12))
            peak_list.append(np.max(np.abs(fr), axis=1))
            read += len(x)
            if on_progress and total:
                on_progress(read / total)
    rms = np.concatenate(rms_list) if rms_list else np.zeros(1, np.float32)
    peak = np.concatenate(peak_list) if peak_list else np.zeros(1, np.float32)
    db = 20 * np.log10(rms + 1e-9)
    floor = float(np.percentile(db, 10))
    speech_level = float(np.percentile(db, 70))
    silence_thr = max(floor + 6.0, min(-38.0, speech_level - 18.0))
    # Audio without real pauses (constant game sound / music bed) has floor ≈ speech level; never let
    # the threshold climb to within 10 dB of normal speech, or ordinary talking would count as silence.
    silence_thr = min(silence_thr, speech_level - 10.0)
    silent = db < silence_thr
    # Local baseline (median over 30 s blocks, *voiced frames only*) so loud moments
    # are relative to the streamer's normal speaking volume — pauses/silence must not
    # drag the baseline down or inflate its spread.
    # Baseline = 40th percentile of voiced frames in 10 s blocks, then the median of
    # those over a ±3 min window. Bursts of shouting cannot move it unless they fill
    # most of the window. Excitement is measured in units of 3 dB above that baseline
    # (shouting/reactions are typically +6…+15 dB over normal speech).
    blk = 100
    nb = int(np.ceil(len(db) / blk))
    voiced = db[~silent]
    g_base = float(np.percentile(voiced, 40)) if len(voiced) else float(np.median(db))
    pblk = np.full(nb, np.nan)
    for i in range(nb):
        v = db[i * blk:(i + 1) * blk][~silent[i * blk:(i + 1) * blk]]
        if len(v) >= 15:
            pblk[i] = np.percentile(v, 40)
    med = np.empty(nb)
    for i in range(nb):
        w = pblk[max(0, i - 18):i + 19]
        w = w[~np.isnan(w)]
        med[i] = float(np.median(w)) if len(w) >= 3 else g_base
    centers = (np.arange(nb) + 0.5) * blk
    idx = np.arange(len(db))
    base = np.interp(idx, centers, med) if nb > 1 else np.full(len(db), med[0] if nb else 0)
    excite = np.clip((db - base) / 3.0, -3.0, 10.0)  # clamp so silence doesn't dominate averages
    return {"rms_db": db.astype(np.float32), "peak": peak.astype(np.float32), "silent": silent,
            "excite": excite.astype(np.float32), "floor_db": floor, "silence_db": silence_thr}


def save(path: Path, a: dict) -> None:
    np.savez_compressed(path, rms_db=a["rms_db"], peak=a["peak"], silent=a["silent"], excite=a["excite"],
                        floor_db=np.array([a["floor_db"]]), silence_db=np.array([a["silence_db"]]))


def load(path: Path) -> dict:
    z = np.load(path)
    return {"rms_db": z["rms_db"], "peak": z["peak"], "silent": z["silent"], "excite": z["excite"],
            "floor_db": float(z["floor_db"][0]), "silence_db": float(z["silence_db"][0])}


def window(arr: np.ndarray, start: float, end: float) -> np.ndarray:
    a, b = int(start / HOP), int(end / HOP)
    return arr[max(0, a):max(a + 1, min(len(arr), b))]


def silences(a: dict, min_len: float = 0.6) -> list[tuple[float, float]]:
    s = a["silent"].astype(np.int8)
    d = np.diff(np.concatenate([[0], s, [0]]))
    starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
    return [(st * HOP, en * HOP) for st, en in zip(starts, ends) if (en - st) * HOP >= min_len]
