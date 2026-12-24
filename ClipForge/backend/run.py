"""Start the ClipForge Studio API on 127.0.0.1 (single process; jobs run in worker threads)."""
from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import API_HOST, API_PORT  # noqa: E402


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((API_HOST, port)) == 0


if __name__ == "__main__":
    if port_in_use(API_PORT):
        print(f"[backend] Port {API_PORT} is already in use — ClipForge backend is probably already running.")
        sys.exit(3)
    import uvicorn
    uvicorn.run("app.main:app", host=API_HOST, port=API_PORT, log_level="info", workers=1,
                access_log=False, timeout_keep_alive=30)
