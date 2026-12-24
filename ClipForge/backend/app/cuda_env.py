"""Make pip-installed NVIDIA runtime DLLs (cuBLAS, NVRTC) visible on Windows.

CTranslate2 loads cuBLAS lazily with LoadLibrary, so the folders must be on both
the DLL search path and PATH before the first CUDA call.
"""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

_done = False
_dll_handles = []


def setup() -> list[str]:
    global _done
    added: list[str] = []
    if _done or os.name != "nt":
        return added
    _done = True
    for sp in map(Path, sys.path):
        base = sp / "nvidia"
        if not base.is_dir():
            continue
        for bin_dir in base.glob("*/bin"):
            if any(bin_dir.glob("*.dll")):
                try:
                    _dll_handles.append(os.add_dll_directory(str(bin_dir)))
                except OSError:
                    continue
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
                added.append(str(bin_dir))
    return added


def runtime_error() -> str | None:
    """Avoid initializing a half-installed CUDA runtime in the transcription process."""
    if os.name == "nt":
        setup()
        for name in ("cublasLt64_12.dll", "cublas64_12.dll"):
            try:
                ctypes.WinDLL(name)
            except OSError as exc:
                return f"{name} unavailable ({exc})"
    return None
