"""Speech transcription with faster-whisper (CTranslate2).

* Audio is read from the 16 kHz WAV in ~10 minute chunks, so an 8 hour stream
  never has to be loaded into RAM.
* Chunk boundaries are moved to the quietest point nearby so words are not cut.
* Each finished chunk is checkpointed; a retried job resumes where it stopped.
* The CUDA path is verified with a real encode; failures fall back step by step
  (float16 -> int8_float16 -> int8 -> CPU) instead of assuming the GPU works.
"""
from __future__ import annotations

import json
import threading
import time
import os
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from .. import cuda_env, hardware, settings_store
from ..config import MODELS_DIR
from ..jobs import Cancelled, JobContext

cuda_env.setup()

SR = 16000
CHUNK_SEC = 600
_model_lock = threading.Lock()
_model: Any = None
_model_key: tuple | None = None

MODEL_SIZES_MB = {"tiny": 75, "base": 145, "small": 485, "medium": 1500, "large-v3": 3100,
                  "large-v3-turbo": 1600, "distil-large-v3": 1500}


def _resolve(cfg: dict) -> tuple[str, str, str]:
    rec = hardware.detect()["recommended"]
    model = cfg.get("model", "auto")
    device = cfg.get("device", "auto")
    compute = cfg.get("compute_type", "auto")
    if device == "auto":
        device = rec["whisper_device"]
    if model == "auto":
        model = rec["whisper_model"]
        if model == "small" and not (MODELS_DIR / "small" / "model.bin").is_file() and _cached_base():
            model = "base"
    if cfg.get("model","auto") == "auto" and os.getenv("CLIPSCOUT_SPEECH") and not (MODELS_DIR/model/"model.bin").exists():
        model = "small"
    if compute == "auto":
        compute = rec["whisper_compute_type"] if device == "cuda" else "int8"
    return model, device, compute


def _cached_base() -> Path | None:
    # Reuse an existing, complete local model without accessing HF credentials.
    hub = Path.home() / ".cache" / "huggingface" / "hub"
    for snapshot in (hub / "models--Systran--faster-whisper-base" / "snapshots").glob("*"):
        if all((snapshot / f).is_file() for f in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")):
            return snapshot
    return None


def _load(model: str, device: str, compute: str, allow_download: bool, log: Callable[[str], None]):
    from faster_whisper import WhisperModel
    local = MODELS_DIR / model
    if model=="small" and os.getenv("CLIPSCOUT_SPEECH") and not (local/"model.bin").is_file():
        local = Path(os.environ["CLIPSCOUT_SPEECH"])
    if model == "base" and not local.exists():
        local = _cached_base() or local
    if (local / "model.bin").is_file():
        return WhisperModel(str(local), device=device, compute_type=compute, cpu_threads=6, local_files_only=True)
    try:
        return WhisperModel(model, device=device, compute_type=compute, download_root=str(MODELS_DIR),
                            local_files_only=True)
    except Exception as err:  # noqa: BLE001 - not cached yet
        if not allow_download:
            raise RuntimeError(f"Whisper model '{model}' is not downloaded and model downloads are disabled "
                               "in Settings → Privacy.") from err
        log(f"Downloading Whisper model '{model}' (~{MODEL_SIZES_MB.get(model, '?')} MB, first run only) "
            "from Hugging Face…")
        return WhisperModel(model, device=device, compute_type=compute, download_root=str(MODELS_DIR))


def get_model(log: Callable[[str], None] = print, *, force_cpu: bool = False, prefer_gpu: bool = False):
    """Load (or reuse) the Whisper model, verifying the device actually works."""
    global _model, _model_key
    s = settings_store.load()
    cfg = s["transcription"]
    model, device, compute = _resolve(cfg)
    if prefer_gpu:
        device, compute = "cuda", "int8_float16"
    if force_cpu:
        device, compute = "cpu", "int8"
    with _model_lock:
        if _model is not None and _model_key == (model, device, compute):
            return _model
        _model, _model_key = None, None
        attempts: list[tuple[str, str]] = []
        last_err = cuda_env.runtime_error() if device == "cuda" else None
        if device == "cuda" and not last_err:
            for ct in [compute, "float16", "int8_float16", "int8"]:
                if (("cuda", ct)) not in attempts:
                    attempts.append(("cuda", ct))
        attempts.append(("cpu", "int8"))
        for dev, ct in attempts:
            try:
                log(f"Loading Whisper '{model}' on {dev.upper()} ({ct})")
                m = _load(model, dev, ct, s["privacy"]["allow_model_downloads"], log)
                # Real verification: one encoder pass over one second of silence.
                segs, _ = m.transcribe(np.zeros(SR, dtype=np.float32), language="en", vad_filter=False,
                                       without_timestamps=True)
                list(segs)
                _model, _model_key = m, (model, device, compute)
                hardware.runtime_status.update({"whisper_device": dev, "whisper_compute_type": ct,
                                                "whisper_model": model, "whisper_error": last_err})
                if dev != device or ct != compute:
                    log(f"Using fallback {dev}/{ct} (preferred {device}/{compute} failed: {last_err})")
                return m
            except Exception as e:  # noqa: BLE001
                m = None
                last_err = f"{dev}/{ct}: {e}"
                log("Whisper load failed – " + last_err[:300])
        raise RuntimeError(f"Could not load any Whisper configuration. Last error: {last_err}")


def unload() -> None:
    global _model, _model_key
    with _model_lock:
        _model, _model_key = None, None


def _boundaries(total: float, rms_db: np.ndarray | None, hop: float) -> list[tuple[float, float]]:
    cuts = [0.0]
    t = CHUNK_SEC
    while t < total - 30:
        cut = t
        if rms_db is not None and len(rms_db):
            lo, hi = int((t - 20) / hop), int((t + 20) / hop)
            window = rms_db[max(0, lo):min(len(rms_db), hi)]
            if len(window):
                cut = (max(0, lo) + int(np.argmin(window))) * hop
        cuts.append(cut)
        t = cut + CHUNK_SEC
    cuts.append(total)
    return list(zip(cuts[:-1], cuts[1:]))


def _read(wav: wave.Wave_read, start: float, end: float) -> np.ndarray:
    wav.setpos(int(start * SR))
    raw = wav.readframes(int((end - start) * SR))
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _clean(segments: list[dict]) -> list[dict]:
    """Drop typical Whisper hallucinations (repeats over silence, empty text)."""
    out: list[dict] = []
    for s in segments:
        text = s["text"].strip()
        if not text:
            continue
        if s.get("no_speech_prob", 0) > 0.7 and s.get("avg_logprob", 0) < -1.0:
            continue
        if len(out) >= 2 and out[-1]["text"] == text and out[-2]["text"] == text:
            continue
        out.append(s)
    return out


def _read_chunks(path: Path, chunks, language, profile, model):
    done = {}
    if not path.is_file():
        return done
    # A power loss can split the last JSON record, even inside a UTF-8 character.
    with path.open("rb") as f:
        for line in f:
            try:
                rec = json.loads(line)
                i = rec["index"]
                if (type(i) is int and 0 <= i < len(chunks) and chunks[i] == (rec["start"], rec["end"])
                        and rec.get("model") == model and rec.get("requested_language") == language
                        and rec.get("profile", "balanced") == profile and isinstance(rec["segments"], list)
                        and all(isinstance(s, dict) and isinstance(s.get("text"), str)
                                and isinstance(s.get("words"), list) for s in rec["segments"])):
                    done[i] = rec
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
    return done


def _append_chunk(path: Path, record: dict):
    with path.open("ab+") as f:
        if f.tell():
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")  # Isolate an interrupted tail before adding a valid retry.
        f.write((json.dumps(record) + "\n").encode("utf8"))


def transcribe(ctx: JobContext, wav_path: Path, out_dir: Path, language: str | None,
               rms_db: np.ndarray | None, hop: float, on_progress: Callable[[float], None], device: str = "auto", profile: str = "balanced") -> dict:
    s = settings_store.load()["transcription"]
    model = (get_model(ctx.log, force_cpu=True) if device == "cpu" else
             get_model(ctx.log, prefer_gpu=True) if device == "gpu" else get_model(ctx.log))
    dev = hardware.runtime_status.get("whisper_device")
    batched = None
    if dev == "cuda" or language in ("hi", "hinglish"):
        from faster_whisper import BatchedInferencePipeline
        batched = BatchedInferencePipeline(model=model)

    with wave.open(str(wav_path), "rb") as wav:
        total = wav.getnframes() / SR
        chunks = _boundaries(total, rms_db, hop)
        ckpt_path = out_dir / "transcript.chunks.jsonl"
        done = _read_chunks(ckpt_path, chunks, language, profile, hardware.runtime_status.get("whisper_model"))
        if done:
            ctx.log(f"Resuming transcription: {len(done)}/{len(chunks)} chunks already done")
        lang = None if language in (None, "", "auto", "hinglish") else language
        if lang is None and done:
            lang = next(iter(done.values())).get("language")
        t0 = time.time()
        for i, (cs, ce) in enumerate(chunks):
            ctx.check()
            if i in done:
                on_progress(ce / total)
                continue
            audio = _read(wav, cs, ce)
            if audio.size < SR // 2:
                continue
            kwargs: dict[str, Any] = dict(
                language=lang, task="transcribe", word_timestamps=True, beam_size={"fast":1,"quality":7}.get(profile,int(s.get("beam_size",5))),
                multilingual=language in ("auto", "hinglish", None, ""), condition_on_previous_text=False,
            )
            # Errors can surface lazily during iteration, after a successful GPU probe.
            # Only checkpoint a complete chunk. Cancellation must never cause a retry.
            while True:
                try:
                    if batched is not None:
                        # Short windows let Whisper switch languages across speech pauses.
                        # The default 30s batches can drop a short English passage in Hindi.
                        short = language in ("hi", "hinglish") or lang == "hi"
                        if not lang and language != "hinglish":
                            first, _, probs = model.detect_language(audio=audio[:30 * SR])
                            short = first == "hi" or dict(probs).get("hi", 0.0) >= 0.1
                        gen, info = batched.transcribe(audio, batch_size=3 if dev == "cuda" and profile!="fast" else 1,
                                                       chunk_length=9 if short else 30,
                                                       no_repeat_ngram_size=6 if short else 0, **kwargs)
                    else:
                        gen, info = model.transcribe(audio, vad_filter=bool(s.get("vad_filter", True)), **kwargs)
                    segs = []
                    for seg in gen:
                        ctx.check()
                        words = [{"s": round(cs + w.start, 3), "e": round(cs + w.end, 3), "w": w.word,
                                  "p": round(w.probability, 3)} for w in (seg.words or [])]
                        segs.append({"start": round(cs + seg.start, 3), "end": round(cs + seg.end, 3),
                                     "text": seg.text.strip(), "avg_logprob": round(seg.avg_logprob, 3),
                                     "no_speech_prob": round(seg.no_speech_prob, 3), "words": words})
                        on_progress((cs + seg.end) / total)
                        ctx.op(f"Transcribing {fmt_time(cs + seg.end)} / {fmt_time(total)}"
                               f"  ·  chunk {i + 1}/{len(chunks)}  ·  {time.time() - t0:.0f}s elapsed")
                    break
                except Cancelled:
                    raise
                except (RuntimeError, MemoryError) as exc:
                    if dev != "cuda" or batched is None:
                        raise
                    ctx.check()
                    reason = str(exc)[:250]
                    ctx.log(f"GPU transcription interrupted. Retrying this chunk on CPU int8. {reason}")
                    dev = "cpu"
                    batched = model = None
                    unload()
                    model = get_model(ctx.log, force_cpu=True)
                    hardware.runtime_status["whisper_error"] = reason
            if lang is None:
                lang = info.language
                ctx.log(f"Detected language: {lang} (p={info.language_probability:.2f})")
            rec = {"index": i, "profile":profile, "requested_language": language, "start": cs, "end": ce, "language": lang, "segments": segs,
                   "model": hardware.runtime_status.get("whisper_model")}
            _append_chunk(ckpt_path, rec)
            done[i] = rec
            on_progress(ce / total)
    segments: list[dict] = []
    for i in sorted(done):
        segments.extend(done[i]["segments"])
    segments = _clean(segments)
    return {"language": lang or "en", "duration": total, "segments": segments,
            "model": hardware.runtime_status.get("whisper_model"),
            "device": hardware.runtime_status.get("whisper_device"),
            "compute_type": hardware.runtime_status.get("whisper_compute_type")}


def fmt_time(t: float) -> str:
    t = int(max(0, t))
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
