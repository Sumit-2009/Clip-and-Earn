"""Verify or obtain public build inputs. Never reads user settings or personal media."""

from pathlib import Path
import subprocess
import zipfile
from build_release import BUILD, HOME, digest

inputs = {
    "webview.zip": (
        "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3537.50/microsoft.web.webview2.1.0.3537.50.nupkg",
        "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa",
    ),
    "llama-b13638.zip": (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13638/llama-b13638-bin-win-cpu-x64.zip",
        "a95433848762a7c73f20f34df741c4b537e4b4b64b7807c09fd927f0ff731079",
    ),
    "ffmpeg.zip": (
        "https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip",
        "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
    ),
    "build/licenses/node.txt": (
        "https://raw.githubusercontent.com/nodejs/node/v24.19.0/LICENSE",
        "148eacf7863ef4329224a29398623077200a27194aa075569faf4a0a85566ca5",
    ),
    "build/licenses/llama.txt": (
        "https://raw.githubusercontent.com/ggml-org/llama.cpp/b13638/LICENSE",
        "94f29bbed6a22c35b992c5c6ebf0e7c92f13b836b90f36f461c9cf2f0f1d010d",
    ),
    "build/licenses/yunet.txt": (
        "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/LICENSE",
        "c83b8120c50ccbd4c4f96edf53141bdd566ebb8f8e9227e415326aa1b1aba958",
    ),
    "build/licenses/whisper.txt": (
        "https://raw.githubusercontent.com/openai/whisper/main/LICENSE",
        "b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d",
    ),
}
for rel, (url, sha) in inputs.items():
    target = HOME / rel
    target.parent.mkdir(exist_ok=True, parents=True)
    if not target.exists():
        partial = target.with_suffix(".pending")
        subprocess.run(
            ["curl.exe", "-fsSL", "--retry", "3", "-o", str(partial), url], check=True
        )
        if digest(partial) != sha:
            raise ValueError("Integrity error for " + rel)
        partial.rename(target)
    if digest(target) != sha:
        raise ValueError("Review changed build input " + rel)
with zipfile.ZipFile(HOME / "ffmpeg.zip") as archive:
    for name in ("bin/ffmpeg.exe", "bin/ffprobe.exe", "LICENSE"):
        entry = next(x for x in archive.namelist() if x.endswith("/" + name))
        path = HOME / name
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            path.write_bytes(archive.read(entry))
        if path.read_bytes() != archive.read(entry):
            raise ValueError("Unexpected FFmpeg component " + name)
print("Verified build inputs")
