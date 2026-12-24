"""Central paths and runtime constants for ClipForge Studio.

Everything lives under the repository's ``data`` directory so the app is fully
self-contained and nothing is written to cloud storage.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = Path(os.environ.get("CLIPFORGE_DATA_DIR", ROOT_DIR / "data")).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
EXPORTS_DIR = DATA_DIR / "exports"
MODELS_DIR = DATA_DIR / "models"
TMP_DIR = DATA_DIR / "tmp"
DB_PATH = DATA_DIR / "clipforge.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
ASSETS_DIR = BACKEND_DIR / "assets"

API_HOST = "127.0.0.1"
API_PORT = int(os.environ.get("CLIPFORGE_API_PORT", "8000"))
UI_PORT = int(os.environ.get("CLIPFORGE_UI_PORT", "3000"))
FRONTEND_ORIGINS = [
    f"http://localhost:{UI_PORT}",
    f"http://127.0.0.1:{UI_PORT}",
]

# Privacy: make sure no library phones home.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf"))

for _d in (DATA_DIR, PROJECTS_DIR, EXPORTS_DIR, MODELS_DIR, TMP_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def project_dir(project_id: str) -> Path:
    d = PROJECTS_DIR / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def clip_dir(project_id: str, clip_id: str) -> Path:
    d = project_dir(project_id) / "clips" / clip_id
    d.mkdir(parents=True, exist_ok=True)
    return d
