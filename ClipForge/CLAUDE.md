# ClipForge Studio — Claude operating instructions

The user only pastes a YouTube/VOD URL or a video file path. Claude does everything else through the
running ClipForge Studio app (UI http://localhost:3000, API http://127.0.0.1:8000/api). Never ask the
user to operate the app, run commands, or pick timestamps. Do not rebuild or replace the app.

## When the user pastes a URL or a video file

Python: `backend/.venv/Scripts/python.exe -I` (system `python` is not installed).

1. **Analyze** (run in background; it starts the backend if needed and prints progress):
   `backend/.venv/Scripts/python.exe -I scripts/autoclip.py analyze "<url-or-path>"`
   Auto-detects gaming vs podcast vs general, clip-count target by duration, 15–90 s clips.
   Overrides: `--gaming/--no-gaming`, `--style`, `--count`, `--language`, `--max-height`.
2. **Review as the editor**: read `data/autoclip/<project_id>/candidates.json` (transcripts, timestamps,
   local titles). Write `data/autoclip/<project_id>/edits.json`:
   `[{"id": "...", "title": "...", "hook": "...", "description": "...", "hashtags": ["#a"], "category": "funny"}, {"id": "...", "reject": true}]`
   - Rewrite titles/hooks/descriptions/hashtags from the real transcript (curiosity, never misleading).
   - Reject boring, repetitive, context-less or near-duplicate clips; targets are not quotas.
   - Fix boundaries with `"start"`/`"end"` (seconds) if a sentence is cut or context is missing.
3. **Export + QC**: `backend/.venv/Scripts/python.exe -I scripts/autoclip.py export <project_id> --edits <edits.json>`
   Exports 1080×1920 H.264/AAC with burned animated captions (NVENC, 3 in parallel), verifies each file
   (codec, size, duration, A/V length, full decode, black frames, silence), re-exports failures on CPU,
   and writes `%USERPROFILE%\Videos\Clipped Videos\<Title>\clip_001.mp4…, thumbnails/, metadata/,
   clip_report.txt`. Last line `SUMMARY_JSON {...}` has everything for the final answer.
4. **Visual check**: look at `metadata/contact_sheets/clip_NNN.jpg` (4 frames each) for framing and
   caption placement; fix via `PATCH /api/clips/{id}` `{"edit": {...}}` and re-run export if needed.
5. **Final answer**: clip count, total processing time, folder path, titles + durations.

`run` = analyze + export without the review step (local titles only).

## In-app Autopilot (what the user uses directly)
Dashboard / New Project / Autopilot page: paste a link or file path -> "Make clips". Backend
`app/autopilot.py` + `/api/autopilot*` spawns `scripts/autoclip.py run` detached (switches to liveclip for
live streams); runs, logs in `data/autopilot/`. To start a run on the user's behalf, POST
`/api/autopilot {"source": "<url>"}` so it shows in the UI and survives the Claude session.

## Livestreams that are still running
`autoclip.py` detects a live stream and switches to live mode automatically; or run directly (background):
`backend/.venv/Scripts/python.exe -I scripts/liveclip.py "<url>" [--backfill all|none|<minutes>]`
- Fetches the stream by 2-s segment number (YouTube keeps them from the stream start), in 15-min chunks
  with 60 s overlap: backfills what already aired, then each new chunk as soon as it has aired. Each chunk
  is a ClipForge project; clips go into ONE folder per stream, numbered continuously, stream timestamps,
  `youtu.be/<id>?t=` links. Ends by itself when the stream ends. Rerun the same command to resume.
- State: `data/live/<video_id>/state.json` (clips list with `clipforge_clip_id`), chunk files alongside.
- Titles aren't burned into video, so review them anytime without re-rendering:
  `liveclip.py retitle <video_id> edits.json` with `[{"file": "clip_007.mp4", "title": "...", "hook": "...", "hashtags": [...]}, {"num": 9, "reject": true}]`

## App facts
- Restart: `scripts\stop.ps1` then `scripts\start.ps1 -NoBrowser` (backend has no autoreload).
- Refused by design: live-in-progress, DRM, private/members-only, playlists. Diagnose with
  `POST /api/sources/inspect`; report the specific reason.
- PowerShell 5.1 corrupts UTF-8 files: edit with Edit/Write tools, keep `.ps1` ASCII.
