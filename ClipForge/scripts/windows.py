"""Windows launcher. Keep binaries, model weights and private data off the synced Desktop."""
from __future__ import annotations

import hashlib
import json
import msvcrt
import os
import shutil
import socket
import subprocess as sp
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
VENV = HOME / "venv"
PY = VENV / "Scripts/python.exe"
WEB = ROOT / "frontend"
BACK = ROOT / "backend"
NEXT = WEB / "node_modules/next/dist/bin/next"
API = BACK / "run.py"
STATE = HOME / "services.json"
LOGS = HOME / "logs"
LOGS.mkdir(exist_ok=True, parents=True)
BIN = HOME / "bin"
BIN.mkdir(exist_ok=True)
os.environ.update(
    VIRTUAL_ENV=str(VENV),
    PATH=os.pathsep.join([str(BIN), str(PY.parent), os.environ["PATH"]]),
    CLIPFORGE_DATA_DIR=str(HOME / "data"), DO_NOT_TRACK="1", HF_HUB_DISABLE_TELEMETRY="1",
    NEXT_TELEMETRY_DISABLED="1", PYTHONUTF8="1", PYTHONUNBUFFERED="1",
    NO_PROXY="127.0.0.1,localhost", OMP_NUM_THREADS="6", OPENBLAS_NUM_THREADS="1",
)
sys.path.append(str(VENV / "Lib/site-packages"))
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run(*args, cwd=ROOT):
    sp.run(args, cwd=cwd, check=True)


def works(*args):
    try:
        return sp.run(args, stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=40, check=False).returncode == 0
    except (OSError, sp.TimeoutExpired):
        return False


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def media_tools():
    if all(works(name, "-version") for name in ("ffmpeg", "ffprobe")):
        return
    archive = HOME / "ffmpeg.zip"
    expected = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
    if not archive.exists() or digest(archive) != expected:
        print("Downloading FFmpeg 9.1 for this app...")
        run("curl.exe", "-fsSL", "--retry", "3", "-o", archive,
            "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip")
    if digest(archive) != expected:
        raise RuntimeError("FFmpeg integrity check failed.")
    with zipfile.ZipFile(archive) as z:
        for exe in ("ffmpeg.exe", "ffprobe.exe"):
            entry = next(n for n in z.namelist() if n.endswith("/bin/" + exe))
            with z.open(entry) as src, (BIN / exe).open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if not works(BIN / exe, "-version"):
                raise RuntimeError(f"{exe} is unavailable.")


def packages(repair=False):
    if not works(PY, "-V"):
        run(sys.executable, "-m", "venv", "--without-pip", VENV)
    deps = BACK / "requirements.txt"
    gpu = BACK / "requirements-gpu.txt"
    # Avoid loading neural runtimes twice on every launch.
    check = ("from importlib.util import find_spec; from importlib.metadata import version; "
             "assert version('av')=='16.1.0' and all(find_spec(n) for n in "
             "'fastapi uvicorn multipart cv2 numpy yt_dlp psutil faster_whisper httpx anthropic'.split())")
    cuda_missing = shutil.which("nvidia-smi") and not (VENV / "Lib/site-packages/nvidia/cublas/bin/cublas64_12.dll").exists()
    if repair or cuda_missing or not works(PY, "-I", "-c", check):
        print("Checking isolated Python packages...")
        uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv.exe")
        pip = [uv, "pip", "install", "--python", PY, "--only-binary", ":all:"]
        if not Path(uv).is_file():
            run(PY, "-m", "ensurepip")
            pip = [PY, "-m", "pip", "install", "--only-binary", ":all:"]
        run(*pip, "-r", deps)
        if shutil.which("nvidia-smi"):
            try:
                run(*pip, "-r", gpu)
            except sp.CalledProcessError:
                print("CUDA libraries unavailable, CPU fallback enabled.")
        if not works(PY, "-I", "-c", check):
            run(*pip, "--force-reinstall", "-r", deps)
            run(PY, "-I", "-c", check)
    face = BACK / "assets/face_detection_yunet_2023mar.onnx"
    expected = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
    if not face.exists() or digest(face) != expected:
        model = sp.check_output(["git", "show", "62bda5f:backend/assets/" + face.name], cwd=ROOT)
        if hashlib.sha256(model).hexdigest() != expected:
            raise RuntimeError("Invalid face model.")
        face.parent.mkdir(exist_ok=True)
        face.write_bytes(model)


def check_model(repair):
    model = HOME / "data/models/small"
    expected = {
        "model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
        "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
        "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
        "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
    }
    settings = HOME / "data/settings.json"
    if settings.is_file() and not json.loads(settings.read_text("utf-8")).get("privacy", {}).get("allow_model_downloads", True):
        return
    revision = "536b0662742c02347bc0e980a01041f333bce120"
    for name, sha in expected.items():
        target = model / name
        if target.exists() and target.stat().st_size and (not repair or digest(target) == sha):
            continue
        model.mkdir(parents=True, exist_ok=True)
        partial = model / (name + ".download")
        print(f"Restoring verified multilingual Whisper Small file {name}...")
        run("curl.exe", "-fsSL", "--retry", "3", "-o", partial,
            f"https://huggingface.co/Systran/faster-whisper-small/resolve/{revision}/{name}")
        if digest(partial) != sha:
            raise RuntimeError(f"Incorrect model file {name}. Try Repair again.")
        partial.replace(target)


def frontend(port, repair=False):
    if not works("node", "-e", "process.exit(Number(process.versions.node.split('.')[0])>=20 ? 0 : 1)"):
        raise RuntimeError("Node.js 20+ missing. Install from nodejs.org.")
    os.environ["NEXT_PUBLIC_API_URL"] = f"http://127.0.0.1:{port}"
    build, marker = WEB / ".next/BUILD_ID", WEB / ".next/api-port"
    deps = WEB / "node_modules/.package-lock.json"
    if not NEXT.exists() or not deps.exists() or (WEB / "package-lock.json").stat().st_mtime > deps.stat().st_mtime:
        repair = True
        run("npm.cmd", "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=WEB)
    sources = [WEB / "next.config.ts", WEB / "package.json", *(WEB / "src").rglob("*")]
    if (repair or not build.exists() or not marker.exists() or marker.read_text().strip() != str(port)
            or any(p.stat().st_mtime > build.stat().st_mtime for p in sources if p.is_file())):
        print("Building the local interface...")
        try:
            run("node", NEXT, "build", cwd=WEB)
        except sp.CalledProcessError:
            run("npm.cmd", "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=WEB)
            run("node", NEXT, "build", cwd=WEB)
        marker.write_text(str(port), encoding="ascii")


def free_port(start):
    for number in range(start, start + 100):
        try:
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                s.bind(("127.0.0.1", number))
                return number
        except OSError:
            continue
    raise RuntimeError("No free local ports.")


def write_state(state):
    temp = STATE.with_suffix(".new")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temp.replace(STATE)


def owned(state, key):
    import psutil
    item = state.get(key)
    if not item:
        return None
    marker = str(API if key == "backend" else NEXT)
    try:
        p = psutil.Process(item["pid"])
        if p.create_time() == item["created"] and marker in p.cmdline():
            return p
    except psutil.NoSuchProcess:
        pass
    return None


def request(port, path, post=False):
    url = f"http://127.0.0.1:{port}{path}"
    with LOCAL.open(url, data=b"{}" if post else None, timeout=4) as r:
        return r.read()


def ready(state):
    if not all(owned(state, k) for k in ("backend", "frontend")):
        return False
    try:
        return (json.loads(request(state["api"], "/api/health"))["ok"]
                and b"ClipScout AI" in request(state["ui"], "/"))
    except (OSError, ValueError, KeyError):
        return False


def start_one(state, key, cwd, *cmd):
    import psutil
    with (LOGS / (key + ".log")).open("ab") as out:
        proc = sp.Popen(cmd, cwd=cwd, stdin=sp.DEVNULL, stdout=out, stderr=sp.STDOUT,
                        creationflags=sp.CREATE_NO_WINDOW | sp.CREATE_NEW_PROCESS_GROUP)
    state[key] = {"pid": proc.pid, "created": psutil.Process(proc.pid).create_time()}
    write_state(state)


def stop(state):
    if not state:
        return
    import psutil
    if owned(state, "backend"):
        try:
            for r in json.loads(request(state["api"], "/api/autopilot")):
                if r["status"] == "running":
                    request(state["api"], f"/api/autopilot/{r['id']}/stop", post=True)
            for j in json.loads(request(state["api"], "/api/jobs?active=true")):
                request(state["api"], f"/api/jobs/{j['id']}/cancel", post=True)
            for _ in range(60):
                if not json.loads(request(state["api"], "/api/jobs?active=true")):
                    break
                time.sleep(0.5)
        except (OSError, ValueError):
            print("Backend unresponsive. Stopping only verified ClipForge processes.")
    for name in ("frontend", "backend"):
        proc = owned(state, name)
        if proc:
            tree = proc.children(recursive=True) + [proc]
            for child in tree:
                try:
                    child.terminate()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(tree, timeout=10)
            if alive:
                raise RuntimeError(f"Could not close {name}. See {LOGS}")
    STATE.unlink(missing_ok=True)


def main():
    action = sys.argv[1]
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state and state.get("root") != str(ROOT):
        raise RuntimeError("Another installation owns this session. Stop it from its own folder first.")
    if action == "stop":
        stop(state)
        print("ClipForge stopped. Projects and exports are safe.")
        return
    repair = action == "repair"
    if repair and state:
        if owned(state, "backend") and (json.loads(request(state["api"], "/api/jobs?active=true"))
                                        or any(r["status"] == "running" for r in json.loads(request(state["api"], "/api/autopilot")))):
            raise RuntimeError("Processing in progress. Let it finish before repairing.")
        stop(state)
        state = {}
    if state and ready(state):
        print("Reusing the active ClipScout AI services.")
    else:
        if state:
            stop(state)
        print("Checking FFmpeg, Python and the local interface...")
        media_tools()
        packages(repair)
        check_model(repair)
        api, ui = free_port(8000), free_port(3000)
        frontend(api, repair)
        os.environ.update(CLIPFORGE_API_PORT=str(api), CLIPFORGE_UI_PORT=str(ui))
        state = {"api": api, "ui": ui, "root": str(ROOT)}
        try:
            start_one(state, "backend", BACK, PY, "-I", API)
            start_one(state, "frontend", WEB, "node", NEXT, "start", "-H", "127.0.0.1", "-p", str(ui))
            for _ in range(100):
                if ready(state):
                    break
                if not all(owned(state, k) for k in ("backend", "frontend")):
                    raise RuntimeError(f"Service exited. See {LOGS}")
                time.sleep(0.6)
            else:
                raise RuntimeError(f"Startup timed out. See {LOGS}")
        except Exception:
            stop(state)
            raise
    url = f"http://localhost:{state['ui']}"
    print(f"ClipScout AI ready at {url} (API port {state['api']})")
    if "--no-browser" not in sys.argv:
        os.startfile(url)


if __name__ == "__main__":
    with (HOME / "launcher.lock").open("a+b") as guard:
        guard.seek(0)
        try:
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print("A launcher action is already in progress.")
        else:
            try:
                main()
            except Exception as exc:  # noqa: BLE001 - keep a readable launcher error on screen
                print(f"ClipForge could not complete this action. {exc}")
                print(f"Logs are in {LOGS}. Try REPAIR-CLIPPER.bat.")
                sys.exit(1)
