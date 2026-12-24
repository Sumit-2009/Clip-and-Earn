# Clip & Earn (AI Clipper)

A local AI video-clipping studio built on **ClipForge Studio** (`ClipForge/`). It turns long videos, YouTube/VOD links, and multi-hour livestream recordings into vertical short clips (Reels, Shorts, TikTok) with face-tracked reframing, animated captions, and a full local editor.

Everything runs locally on your machine—no cloud upload or external account is required.

## Project Structure

- `ClipForge/` — Core application (FastAPI backend, Next.js frontend, Windows desktop wrapper, AI pipeline, tests, and build scripts)
- `START-CLIPPER.bat` — One-click launcher for Windows (`ClipForge\START-CLIPPER.bat`)
- `STOP-CLIPPER.bat` — Stops running backend/frontend services
- `REPAIR-CLIPPER.bat` — Repairs or reinstalls local dependencies
- `README-BEGINNER.md` — Beginner-friendly setup and usage guide
- `PROJECT_STATUS.md`, `PHASE_2_REPORT.md`, `PHASE_3_REPORT.md` — Project status and phase reports

## Quick Start (Windows)

1. Double-click **`START-CLIPPER.bat`** (or `ClipForge\start.bat`).
   - On first run, it installs Python packages, GPU libraries (if an NVIDIA GPU is detected), face-detection assets, and builds the Next.js frontend.
   - The local UI opens at `http://localhost:3000` (API on `http://127.0.0.1:8000`).
2. Double-click **`STOP-CLIPPER.bat`** to shut down all services.
3. Double-click **`REPAIR-CLIPPER.bat`** if dependencies need to be repaired.

### Requirements

- Windows 10 / 11
- Python 3.10+
- Node.js 20+
- FFmpeg on `PATH`
- NVIDIA GPU (optional, for faster transcription and NVENC encoding)

## Documentation

- Full studio documentation: [ClipForge/README.md](ClipForge/README.md)
- Beginner guide: [README-BEGINNER.md](README-BEGINNER.md)
- Getting started: [ClipForge/START_HERE.md](ClipForge/START_HERE.md)
- API setup: [ClipForge/API_SETUP.md](ClipForge/API_SETUP.md)
- Troubleshooting: [ClipForge/TROUBLESHOOTING.md](ClipForge/TROUBLESHOOTING.md)

## License

MIT License — see [LICENSE](LICENSE).
