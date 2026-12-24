# Contributing to ClipForge Studio

Thanks for helping! This guide covers setting up a dev environment, the checks every change has to
pass, and the project's ground rules.

## Ground rules

1. **Local-first.** Nothing may upload user media, add telemetry or analytics, or call the network
   unless the user explicitly starts it (a URL import, a model download, an AI provider they
   configured).
2. **No fake work.** Progress bars report real work. Scores are labelled as rankings, not virality
   predictions. Features either work or are clearly marked as unavailable.
3. **Respect platforms.** No DRM circumvention, no cookie or login scraping, no downloading private
   content.
4. **Preview = export.** If you change a layout or caption style in `backend/app/pipeline/render.py`
   or `captions.py`, mirror it in `frontend/src/lib/geometry.ts` / `captions.tsx`, and keep the tests
   passing.

## Development setup

Requirements: Python 3.10+ (CI uses 3.12 and 3.14), Node.js 20+, and FFmpeg on PATH.

```bat
setup.bat                                   :: venv, Python deps, face model, UI build
backend\.venv\Scripts\pip install -r backend\requirements-dev.txt
```

Run the two halves separately while developing:

```bat
:: API with auto-reload on http://127.0.0.1:8000  (docs at /api/docs)
cd backend && .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

:: UI with hot reload on http://localhost:3000
cd frontend && set NEXT_TELEMETRY_DISABLED=1 && npm run dev
```

On Linux/macOS use `backend/.venv/bin/python` and `export NEXT_TELEMETRY_DISABLED=1`. The start/stop
scripts are Windows-only, but the app itself is plain Python + Node.

Set `CLIPFORGE_DATA_DIR` to keep your test projects away from your real `data/` folder.

## Checks (CI runs exactly these)

```bat
cd backend
.venv\Scripts\python -m ruff check app tests run.py ..\scripts
.venv\Scripts\python -m pytest

cd ..\frontend
npx eslint src
npx tsc --noEmit
npx next build
```

The backend tests use a throwaway data directory. FFmpeg-dependent tests (every layout's filter
graph is actually rendered and its output size verified) are skipped when FFmpeg isn't installed.

## Where things live

| Area | Files |
|---|---|
| HTTP API, security guard | `backend/app/main.py` |
| Job queue (3 lanes) | `backend/app/jobs.py` |
| Pipeline stages | `backend/app/pipeline/process.py` |
| Transcription | `backend/app/pipeline/transcribe.py` |
| Moment detection & scoring | `backend/app/pipeline/moments.py`, `lexicon.py` |
| Reframing, safe areas, frame rate | `backend/app/pipeline/reframe.py` |
| Captions (layout + ASS) | `backend/app/pipeline/captions.py` |
| FFmpeg filter graphs, export presets | `backend/app/pipeline/render.py` |
| Autopilot (CLI pipeline runner) | `backend/app/autopilot.py`, `scripts/autoclip.py`, `scripts/liveclip.py` |
| UI pages | `frontend/src/app/**/page.tsx` |
| Canvas preview of layouts | `frontend/src/lib/geometry.ts` |

## Pull requests

- Keep PRs focused. Add or adjust tests for behavior changes.
- Describe what you changed **and how you verified it** (tests, a real export, a screenshot for UI).
- For moment-detection changes, include before/after clip lists on at least one real video.
- Windows note: Windows PowerShell 5.1 rewrites UTF-8 files as ANSI. Use an editor or Python for
  text edits, and keep `.ps1` files pure ASCII.

## Reporting bugs

Use the issue templates. Include the job log (Processing Queue → expand the job), your OS, GPU, and
the FFmpeg version from *Settings → Hardware*. Never attach media you don't have the rights to share.
Security issues go through [SECURITY.md](SECURITY.md), not public issues.

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE) and
that you'll follow the [Code of Conduct](CODE_OF_CONDUCT.md).
