"""Startup hardware / toolchain detection.

Nothing here is assumed: GPU encoders are verified with a real one-frame test
encode and CUDA transcription is verified when the Whisper model is first
loaded (see ``pipeline.transcribe``).
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading
from typing import Any

import psutil

from .config import DATA_DIR

_cache: dict[str, Any] | None = None
_lock = threading.Lock()
# Filled in at runtime by the transcriber after a real model load.
runtime_status: dict[str, Any] = {"whisper_device": None, "whisper_compute_type": None, "whisper_error": None}

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def run(cmd: list[str], timeout: float = 20) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          creationflags=NO_WINDOW, encoding="utf-8", errors="replace")


def ffmpeg_bin() -> str | None:
    return shutil.which("ffmpeg")


def ffprobe_bin() -> str | None:
    return shutil.which("ffprobe")


def _cpu_name() -> str:
    if os.name == "nt":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def _nvidia_gpus() -> list[dict[str, Any]]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return []
    try:
        r = run([smi, "--query-gpu=name,driver_version,memory.total,compute_cap", "--format=csv,noheader,nounits"])
    except (OSError, subprocess.TimeoutExpired):
        return []
    gpus = []
    for line in r.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4:
            gpus.append({"vendor": "NVIDIA", "name": parts[0], "driver": parts[1],
                         "memory_mb": int(float(parts[2])) if parts[2].replace(".", "").isdigit() else None,
                         "compute_capability": parts[3]})
    return gpus


def _other_gpus() -> list[str]:
    if os.name != "nt":
        return []
    try:
        r = run(["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_VideoController).Name"], timeout=15)
        return [l.strip() for l in r.stdout.splitlines() if l.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def _ffmpeg_version(binary: str | None) -> str | None:
    if not binary:
        return None
    try:
        out = run([binary, "-version"]).stdout.splitlines()[0]
        m = re.search(r"version (\S+)", out)
        return m.group(1) if m else out
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return None


def _test_encoder(encoder: str) -> bool:
    """Encode a few tiny frames to verify the encoder really works on this machine."""
    ff = ffmpeg_bin()
    if not ff:
        return False
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2",
           "-c:v", encoder, "-f", "null", "-"]
    try:
        r = run(cmd, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _cuda_info() -> dict[str, Any]:
    info: dict[str, Any] = {"available": False, "devices": 0, "compute_types": []}
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
        info["devices"] = n
        if n:
            info["available"] = True
            info["compute_types"] = sorted(ctranslate2.get_supported_compute_types("cuda"))
        info["ctranslate2"] = ctranslate2.__version__
    except Exception as e:  # noqa: BLE001 - report any import/driver failure
        info["error"] = str(e)
    return info


def detect(force: bool = False) -> dict[str, Any]:
    global _cache
    with _lock:
        if _cache is not None and not force:
            return {**_cache, "runtime": dict(runtime_status)}
        ff, fp = ffmpeg_bin(), ffprobe_bin()
        encoders = {}
        if ff:
            listing = run([ff, "-hide_banner", "-encoders"]).stdout
            for enc in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
                encoders[enc] = bool(re.search(rf"\b{enc}\b", listing)) and _test_encoder(enc)
        vm = psutil.virtual_memory()
        du = shutil.disk_usage(DATA_DIR)
        nv = _nvidia_gpus()
        cuda = _cuda_info()
        _cache = {
            "os": {"system": platform.system(), "release": platform.release(), "version": platform.version(),
                   "machine": platform.machine(), "python": platform.python_version()},
            "cpu": {"name": _cpu_name(), "physical_cores": psutil.cpu_count(logical=False),
                    "logical_cores": psutil.cpu_count(logical=True)},
            "ram": {"total_gb": round(vm.total / 1024**3, 1), "available_gb": round(vm.available / 1024**3, 1)},
            "gpus": nv,
            "gpu_names": _other_gpus() or [g["name"] for g in nv],
            "cuda": cuda,
            "ffmpeg": {"path": ff, "version": _ffmpeg_version(ff)},
            "ffprobe": {"path": fp, "version": _ffmpeg_version(fp)},
            "encoders": encoders,
            "disk": {"path": str(DATA_DIR), "free_gb": round(du.free / 1024**3, 1),
                     "total_gb": round(du.total / 1024**3, 1)},
        }
        _cache["recommended"] = recommend(_cache)
        return {**_cache, "runtime": dict(runtime_status)}


def recommend(hw: dict[str, Any]) -> dict[str, Any]:
    cuda_ok = hw["cuda"].get("available")
    cc = (hw["gpus"][0]["compute_capability"] if hw["gpus"] else "") or ""
    try:
        major = int(cc.split(".")[0]) if cc else 0
    except ValueError:
        major = 0
    vram = (hw["gpus"][0].get("memory_mb") or 0) if hw["gpus"] else 0
    if cuda_ok:
        # Blackwell (sm_120) cards fail with int8_float16 in CTranslate2; float16 works.
        compute = "float16" if major >= 12 or "int8_float16" not in hw["cuda"]["compute_types"] else "int8_float16"
        model = "small" if vram >= 3000 else "base"
        device = "cuda"
    else:
        compute, device = "int8", "cpu"
        model = "small" if (hw["cpu"]["logical_cores"] or 4) >= 8 else "base"
    enc = hw["encoders"]
    encoder = "h264_nvenc" if enc.get("h264_nvenc") else "libx264"
    return {"whisper_device": device, "whisper_compute_type": compute, "whisper_model": model,
            "video_encoder": encoder}


def best_encoder(preference: str = "auto") -> str:
    hw = detect()
    enc = hw["encoders"]
    if preference in ("x264", "libx264"):
        return "libx264"
    if preference in ("auto", "nvenc") and enc.get("h264_nvenc"):
        return "h264_nvenc"
    return "libx264"
