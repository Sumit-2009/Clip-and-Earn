"""Windows x64 private build. Only explicit application and runtime inputs."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipForge-Sumit"
BUILD = HOME / "build"
APP = BUILD / "app"
RELEASE = ROOT / "release"
VERSION = "1.0.0-rc.1"
ZIP = RELEASE / f"ClipScoutAI-Portable-{VERSION}.zip"
SETUP = RELEASE / f"ClipScoutAI-Setup-{VERSION}.exe"
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
WEB = "Microsoft.Web.WebView2."
DOCS = [
    "START_HERE.md",
    "TROUBLESHOOTING.md",
    "THIRD_PARTY_NOTICES.md",
    "RELEASE_NOTES.md",
]


def digest(file):
    with file.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def put(source, dest):
    target = APP / dest
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def tree(src, dest, *skip):
    shutil.copytree(
        src,
        APP / dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "*.pyc",
            "*.pyo",
            "*.pdb",
            "*.map",
            "direct_url.json",
            ".env*",
            ".git",
            *skip,
        ),
    )


def reset(target):
    if target.exists():
        assert (
            target.resolve().is_relative_to(BUILD.resolve())
            and not target.is_junction()
            and not target.is_symlink()
        )
        if target == APP and not (target / ".build-tree").exists():
            raise RuntimeError("Unrecognized staging directory")
        shutil.rmtree(target)
    target.mkdir(parents=True)


def runtime():
    reset(APP)
    (APP / ".build-tree").touch()
    base = Path(sys.base_prefix)
    assert sys.version_info[:2] == (3, 13) and sys.maxsize > 2**32
    for item in [
        "python.exe",
        "pythonw.exe",
        "python313.dll",
        "python3.dll",
        "LICENSE.txt",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    ]:
        put(base / item, "python/" + item)
    tree(base / "DLLs", "python/DLLs", "*tcl*", "*tk*", "*_test*")
    tree(
        base / "Lib",
        "python/Lib",
        "site-packages",
        "test",
        "tests",
        "ensurepip",
        "idlelib",
        "tkinter",
        "turtledemo",
        "venv",
    )
    tree(
        Path(sys.prefix) / "Lib/site-packages",
        "python/Lib/site-packages",
        "_virtualenv*",
        "tests",
        "test",
        "ruff*",
        "pytest*",
        "_pytest",
        "pip",
        "pip-*",
        "pygments*",
        "iniconfig*",
        "pluggy*",
        "py.py",
        "*.lib",
        "include",
        "nvblas*",
        "*.alt.dll",
    )
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        put(HOME / "bin" / name, "bin/" + name)
    put(HOME / "LICENSE", "licenses/ffmpeg.txt")
    put(ROOT / "LICENSE", "licenses/clipforge.txt")
    tree(BUILD / "licenses", "licenses")
    put(shutil.which("node.exe"), "bin/node.exe")
    model = HOME / "data/models/small"
    for name, sha in zip(
        ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
        [
            "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
            "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
            "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
            "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
        ],
    ):
        assert digest(model / name) == sha, name
        put(model / name, "speech/small/" + name)
    for file, sha in [
        (
            "webview.zip",
            "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa",
        ),
        (
            "llama-b13638.zip",
            "a95433848762a7c73f20f34df741c4b537e4b4b64b7807c09fd927f0ff731079",
        ),
    ]:
        assert digest(HOME / file) == sha
        with zipfile.ZipFile(HOME / file) as z:
            for name in z.namelist():
                leaf = Path(name).name
                if file == "webview.zip":
                    if name == "LICENSE.txt":
                        (APP / "licenses/webview.txt").write_bytes(z.read(name))
                    elif name in [
                        "lib/net462/" + WEB + x + ".dll" for x in ("Core", "WinForms")
                    ] + ["runtimes/win-x64/native/WebView2Loader.dll"]:
                        (APP / leaf).write_bytes(z.read(name))
                elif leaf.startswith(("ggml-cpu-", "LICENSE-")) or leaf in (
                    "ggml-base.dll",
                    "ggml.dll",
                    "libomp.dll",
                    "llama-server.exe",
                    "llama-server-impl.dll",
                    "llama-common.dll",
                    "llama.dll",
                    "mtmd.dll",
                ):
                    (APP / "llama").mkdir(exist_ok=True)
                    (APP / "llama" / leaf).write_bytes(z.read(name))
    print("Runtime staged", APP)


def frontend():
    front = ROOT / "frontend"
    dest = BUILD / "ui"
    dest.mkdir(exist_ok=True)
    for name in [
        "package.json",
        "package-lock.json",
        "tsconfig.json",
        "next.config.ts",
    ]:
        shutil.copyfile(front / name, dest / name)
    for name in ["src", "public"]:
        reset(dest / name)
        tree(front / name, dest / name)
    if not (dest / "node_modules").exists():
        subprocess.run(
            [
                shutil.which("npm.cmd"),
                "ci",
                "--ignore-scripts",
                "--prefer-offline",
                "--no-fund",
                "--no-audit",
            ],
            cwd=dest,
            check=True,
        )
    subprocess.run(
        ["node", "node_modules/next/dist/bin/next", "build"],
        cwd=dest,
        check=True,
        env={
            **os.environ,
            "CLIPSCOUT_PACK": "1",
            "NEXT_PUBLIC_API_URL": "desktop",
            "NEXT_TELEMETRY_DISABLED": "1",
        },
    )
    reset(APP / "ui")
    tree(dest / ".next/standalone", "ui", "cache")
    tree(dest / ".next/static", "ui/.next/static")
    tree(dest / "public", "ui/public")
    finalize_ui(dest)


def finalize_ui(dest):
    licenses = APP / "licenses" / "web"
    licenses.mkdir(parents=True, exist_ok=True)
    for license in (dest / "node_modules").rglob("*"):
        if license.is_file() and license.name.lower() in {
            "license",
            "license.md",
            "license.txt",
            "notice",
            "copyright",
            "third_party_notices.txt",
        }:
            relative = license.relative_to(dest / "node_modules")
            put(license, licenses / ("-".join(relative.parts)))
    server = APP / "ui/server.js"
    server.write_text(
        server.read_text(encoding="utf8").replace(json.dumps(str(dest))[1:-1], "."),
        encoding="utf8",
    )
    # Absolute build roots are not needed by the production server.
    for f in (APP / "ui").rglob("*.json"):
        if "node_modules" not in f.parts:
            s = f.read_text(encoding="utf8")
            f.write_text(s.replace(json.dumps(str(dest))[1:-1], "."), encoding="utf8")


def compile_cs(name, target, *args):
    subprocess.run(
        [
            str(CSC),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/codepage:65001",
            "/win32icon:" + str(ROOT / "desktop/ClipScout.ico"),
            "/win32manifest:" + str(ROOT / "desktop/app.manifest"),
            "/r:System.Web.Extensions.dll",
            "/r:System.IO.Compression.dll",
            "/r:System.IO.Compression.FileSystem.dll",
            "/out:" + str(target),
            *args,
            str(ROOT / "desktop" / name),
        ],
        check=True,
    )


def code():
    tree(ROOT / "backend/app", "backend/app")
    for file in [
        "backend/run.py",
        "backend/assets/face_detection_yunet_2023mar.onnx",
        "scripts/autoclip.py",
        "scripts/liveclip.py",
        "scripts/scout_model.py",
    ]:
        put(ROOT / file, file)
    compile_cs(
        "Desktop.cs",
        APP / "ClipScoutAI.exe",
        str(ROOT / "desktop/Services.cs"),
        *["/r:" + str(APP / (WEB + n + ".dll")) for n in ("WinForms", "Core")],
    )
    compile_cs(
        "Setup.cs",
        APP / "Uninstall.exe",
        "/define:REMOVE",
        str(ROOT / "desktop/Shortcuts.cs"),
    )


def archive():
    RELEASE.mkdir(exist_ok=True)
    assert not (APP / "qa.install").exists()
    for d in DOCS:
        put(ROOT / d, d)
        shutil.copyfile(ROOT / d, RELEASE / d)
    files = sorted(
        f
        for f in APP.rglob("*")
        if f.is_file() and f.name not in (".build-tree", "integrity.tsv", "qa.install")
    )
    with (APP / "integrity.tsv").open("w", encoding="utf8") as m:
        for file in files:
            assert (
                not file.is_symlink()
                and file.suffix.lower()
                not in {".mp4", ".db", ".wav", ".log", ".sqlite", ".key"}
                and file.name not in {"settings.json", "transcript.json", "runs.json"}
            )
            print(digest(file), file.relative_to(APP).as_posix(), sep="\t", file=m)
    with zipfile.ZipFile(
        ZIP.with_suffix(".partial"), "w", zipfile.ZIP_DEFLATED, compresslevel=1
    ) as z:
        for file in files + [APP / "integrity.tsv"]:
            z.write(file, file.relative_to(APP).as_posix())
    ZIP.with_suffix(".partial").replace(ZIP)
    print(ZIP, ZIP.stat().st_size)


def installer():
    checksum = digest(ZIP)
    (BUILD / "Payload.cs").write_text(
        'class Payload { public const string Hash="' + checksum + '"; }'
    )
    tmp = SETUP.with_suffix(".partial.exe")
    compile_cs(
        "Setup.cs", tmp, str(BUILD / "Payload.cs"), str(ROOT / "desktop/Shortcuts.cs")
    )
    with tmp.open("ab") as exe, ZIP.open("rb") as z:
        shutil.copyfileobj(z, exe, 1024 * 1024)
        exe.write(ZIP.stat().st_size.to_bytes(8, "little"))
    tmp.replace(SETUP)
    with (RELEASE / "CHECKSUMS.txt").open("w") as result:
        for file in [SETUP, ZIP, *[RELEASE / d for d in DOCS]]:
            print(digest(file), file.name, sep="  ", file=result)
    print(SETUP, SETUP.stat().st_size)


if __name__ == "__main__":
    for step in sys.argv[1:] or ["runtime", "frontend", "code", "archive", "installer"]:
        {
            "runtime": runtime,
            "frontend": frontend,
            "code": code,
            "archive": archive,
            "installer": installer,
        }[step]()
