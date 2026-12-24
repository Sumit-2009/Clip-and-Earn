"""Install the optional, local CPU reviewer under LocalAppData. No system installers."""

import concurrent.futures
import hashlib
import os
import time
import zipfile
from pathlib import Path

import httpx

HOME = Path(os.environ.get("CLIPSCOUT_HOME",str(Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit")))
DIR = HOME / "data/models/scout"
MODEL = "Qwen3-1.7B-Q4_K_M.gguf"
URL = "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/"
SHA = "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897"
SIZE = 1107409472
SERVER = "https://github.com/ggml-org/llama.cpp/releases/download/b13638/llama-b13638-bin-win-cpu-x64.zip"
SERVER_SHA = "a95433848762a7c73f20f34df741c4b537e4b4b64b7807c09fd927f0ff731079"


def matches(path, checksum):
    if not path.is_file():
        return False
    with path.open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest() == checksum


def install(progress=None, stop=None):
    DIR.mkdir(exist_ok=True, parents=True)
    target = DIR / MODEL
    with httpx.Client(follow_redirects=True, timeout=100) as client:
        archive = HOME / "llama-b13638.zip"
        if not os.getenv("CLIPSCOUT_LLAMA") and not matches(archive, SERVER_SHA):
            archive.write_bytes(client.get(SERVER).raise_for_status().content)
        if not os.getenv("CLIPSCOUT_LLAMA") and not matches(archive, SERVER_SHA):
            raise ValueError("llama.cpp checksum mismatch")
        if not os.getenv("CLIPSCOUT_LLAMA") and not (HOME / "llama-b13638/llama-server.exe").exists():
            with zipfile.ZipFile(archive) as z:
                z.extractall(HOME / "llama-b13638")
        if matches(target, SHA):
            return
        cache = HOME / "scout-download"
        cache.mkdir(exist_ok=True)
        step = 8 * 1024**2

        def fetch(a):
            b = min(a + step, SIZE) - 1
            path = cache / str(a)
            if path.exists() and path.stat().st_size == b - a + 1:
                return path
            if stop and stop.is_set():
                raise InterruptedError()
            for attempt in range(4):
                try:
                    response = client.get(
                        URL + MODEL, headers={"Range": f"bytes={a}-{b}"}
                    )
                    response.raise_for_status()
                    if response.headers.get("content-range") != f"bytes {a}-{b}/{SIZE}":
                        raise ValueError("Invalid model byte range")
                    path.write_bytes(response.content)
                    return path
                except (httpx.HTTPError, ValueError):
                    if attempt == 3:
                        raise
                    time.sleep(attempt + 1)

        partial = DIR / "scout.part"
        with (
            concurrent.futures.ThreadPoolExecutor(4) as pool,
            partial.open("wb") as writer,
        ):
            parts = []
            for part in pool.map(fetch, range(0, SIZE, step)):
                if stop and stop.is_set():
                    raise InterruptedError()
                writer.write(part.read_bytes())
                if progress:
                    progress(writer.tell())
                parts.append(part)
                if len(parts) % 15 == 0:
                    print(writer.tell(), "bytes", flush=True)
        if not matches(partial, SHA):
            raise ValueError("Qwen checksum mismatch")
        if target.exists() and matches(target, SHA):
            partial.unlink()
        elif not target.exists():
            partial.rename(target)
        else:
            raise ValueError("Existing model has an unexpected checksum")
        for part in parts:
            part.unlink()
    print("Verified", target, target.stat().st_size)


if __name__ == "__main__":
    install()
