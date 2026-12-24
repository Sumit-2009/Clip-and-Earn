"""Test setup: every test session gets its own throwaway data directory.

CLIPFORGE_DATA_DIR must be set before `app.config` is imported, because the config module creates
its folders at import time. Nothing here touches the real `data/` folder.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="clipforge-tests-"))
os.environ["CLIPFORGE_DATA_DIR"] = str(_TMP)
os.environ["CLIPFORGE_API_PORT"] = "8000"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg/FFprobe not on PATH")


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture
def words_sample():
    """Two sentences of word-timed speech, like faster-whisper output."""
    text = ("Here's the thing nobody tells you about money. You need a plan before you need a car.")
    words, t = [], 1.0
    for tok in text.split():
        words.append({"s": round(t, 2), "e": round(t + 0.3, 2), "w": " " + tok, "p": 0.95})
        t += 0.4 if not tok.endswith(".") else 0.9
    return words
