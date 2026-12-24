"""Package the backend fixes separately, preserving the original desktop RC and its build tree."""
from pathlib import Path
import hashlib
import shutil
import tempfile
import zipfile

import build_release as build

# Reuse the exact local, verified runtime, launcher and web build from this private RC.
BASE_SHA256 = "74132aa2806e5666a15d019f1aef72cebb4e16faccd05b398fbeeff4fa36dfeb"
PATCHES = (
    "backend/app/jobs.py", "backend/app/main.py", "backend/app/pipeline/process.py",
    "backend/app/pipeline/render.py", "backend/app/pipeline/timeline.py",
    "backend/app/pipeline/transcribe.py", "scripts/autoclip.py",
)


def package():
    original = build.ZIP
    if build.digest(original) != BASE_SHA256:
        raise RuntimeError("This patch targets the verified personal RC1 ZIP only.")
    output = build.RELEASE / "recovery-1"
    output.mkdir(exist_ok=False)
    build.BUILD = Path(tempfile.mkdtemp(prefix="recovery-build-", dir=build.HOME))
    build.RELEASE = output
    build.ZIP = output / f"ClipScoutAI-Portable-{build.VERSION}-recovery.1.zip"
    build.SETUP = output / f"ClipScoutAI-Setup-{build.VERSION}-recovery.1.exe"
    partial = build.ZIP.with_suffix(".partial")
    with zipfile.ZipFile(original) as old, zipfile.ZipFile(
        partial, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1
    ) as new:
        manifest = {}
        for line in old.read("integrity.tsv").decode("utf8").splitlines():
            digest, name = line.split("\t", 1)
            manifest[name] = digest
        assert set(PATCHES) <= manifest.keys()
        assert set(old.namelist()) == manifest.keys() | {"integrity.tsv"}
        for name, expected in manifest.items():
            if name in PATCHES:
                path = build.ROOT / name
                new.write(path, name)
                manifest[name] = build.digest(path)
            else:
                with old.open(name) as src, new.open(name, "w") as dest:
                    shutil.copyfileobj(src, dest, 1024 * 1024)
        new.writestr("integrity.tsv", "".join(f"{h}\t{n}\n" for n, h in manifest.items()))
    with zipfile.ZipFile(partial) as payload:
        assert len(payload.infolist()) == len(manifest) + 1
        for name, expected in manifest.items():
            with payload.open(name) as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                    raise RuntimeError(f"Manifest mismatch for {name}")
    partial.rename(build.ZIP)
    print("Verified", len(manifest), "files", build.ZIP, flush=True)
    for file in build.DOCS:
        shutil.copyfile(original.parent / file, output / file)
    build.installer()
    with build.SETUP.open("rb") as f:
        f.seek(-8, 2)
        size = int.from_bytes(f.read(), "little")
        assert size == build.ZIP.stat().st_size
        f.seek(-8 - size, 2)
        with build.ZIP.open("rb") as z:
            while block := z.read(1024 * 1024):
                assert f.read(len(block)) == block
    print("Setup payload verified byte for byte", build.SETUP, flush=True)


if __name__ == "__main__":
    package()
