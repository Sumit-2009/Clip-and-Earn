# ClipScout AI | Desktop release and recovery report

24 December 2026 · Private Windows x64 release candidate

## Handoff and preservation

The root workspace contains an existing ClipForge checkout on branch `codex/clipscout-desktop`, starting at commit `71e01b1`. The working tree contained 24 tracked modifications, beyond the 19 expected in the request, and 35 untracked files. All 59 were saved outside the repository at `%LOCALAPPDATA%\ClipForge-Sumit\before-recovery-1798097470.zip`. The archive passed a CRC and byte comparison before edits. No reset, checkout, staging, mass formatting or deletion was used. The old desktop installation, original release, user jobs, earlier exports and old QA database were preserved.

The last prior successful checks on disk were 238 automated tests, frontend lint and installer verification. The last visible run log showed import. SQLite gave the more precise stopping point. Run `5ce4d967da`, project `b1b46a265895`, process job `e65f470a9829` had reached Whisper loading during transcription on attempt 1. The authorized recording and audio analysis already existed. Remaining work was to verify interruption recovery, rerun the job, check exported media and archives, exercise Unicode paths and finish the release evidence.

## Existing desktop architecture

- The .NET Framework 4.8 C# WinForms host opens the existing Next.js standalone UI inside WebView2. The app manages private loopback ports, application processes and an optional tray. The normal service ports are 3000 and 8000 when available.
- The Python API uses FastAPI, Uvicorn, SQLite WAL and separate analysis, render and preview workers. Quick Clip and the approval queue use the existing Autopilot runner. Each run retains metadata and project references. The editor, history, settings and downloaded files remain in their previous locations.
- FFmpeg and FFprobe handle decoding, mono speech extraction, vertical framing, subtitle burn-in, H.264/AAC delivery and verification. Faster Whisper Small supplies multilingual speech timestamps. YuNet, OpenCV, scene and audio measurements support the framing and ranking rules. The tested recovery used local heuristic ranking.
- Optional local Qwen3 1.7B Q4_K_M (1,107,409,472 bytes in the earlier setup), llama.cpp and Ollama settings are separate from the default workflow. External review requires explicit configuration. No transcript was sent to a remote AI provider for these checks. The queue requires approved media. Discovery requires YouTube Data API configuration. There is no automatic publishing.

## Machine and dependencies

HP Victus 15-fa2xxx, Windows 11 Home x64 build 26300, Intel Core i7-13650HX (14 cores and 20 logical CPUs), 23.64 GiB RAM, NVIDIA GeForce RTX 4050 Laptop GPU with 6,141 MiB dedicated memory and driver 610.91. C drive free space was about 122 GiB during packaging. Available RAM varied with workload. CPU fallback uses int8 and libx264. GPU tests used CUDA int8_float16 and NVENC.

The private desktop bundle reuses the RC1 runtime. The recorded environment contains Python 3.13.15, Node 24.19.0, Next.js 16.4.6, React 19.3.0, FFmpeg and FFprobe 9.1, FastAPI 0.164.0, Uvicorn 0.54.0, Faster Whisper 1.2.1, CTranslate2 4.9.0, PyAV 16.1.0, OpenCV headless 5.1.0.95, NumPy 2.5.5, yt-dlp 2026.10.26, CUDA 12 libraries, multilingual Small (about 486 MB), YuNet and the local llama.cpp runtime. The optional Qwen weights are separate. See backend requirements, [build guide](BUILD_GUIDE.md) and [third-party notices](THIRD_PARTY_NOTICES.md) for inputs and licenses.

## Incremental changes

| Files | Change and observed problem |
| --- | --- |
| `backend/app/jobs.py`, `backend/app/main.py` | A repeated Retry could mark a ready project processing or launch another export from an old failed run. Both regressions failed before the fix. Retry and cancellation now serialize with queue claims. A delivered retry reopens its result. Generate Again remains explicit. |
| `backend/app/pipeline/process.py`, `transcribe.py` | Cache writes use a temporary file and replace on success. Incomplete analysis can be rebuilt. Speech checkpoint records are read individually so a torn Unicode tail does not invalidate earlier completed chunks. Appending a retry starts a separate line. |
| `backend/app/pipeline/timeline.py`, `render.py` | Integer frame selection and cumulative 48 kHz sample boundaries avoid repeated audio block rounding across cuts. The original caption and framing effects still precede the common edit timeline. |
| `scripts/autoclip.py` | Safe state writes, resumed-at timing, recovery if the process history was cleared, and stricter probe, stream timing, format and decode checks. The previous timer included overnight downtime. |
| `scripts/verify_run.py` | Waveform samples stay within retained intervals. Verify the actual HTTP byte range, stream count, membership, CRC, SHA-256 and UTF-8 post text. Duplicate archive entries fail. |
| `backend/tests/test_recovery.py`, `scripts/check_recovery.py`, `scripts/check_cut_sync.py` | Regression suite, isolated replay from the actual stopped desktop QA fixture and controlled media checks. |
| `scripts/build_recovery.py` | Package only seven changed runtime modules into a separate recovery release. Keep the original launcher, UI, model, release files and install intact. |

## Results

1. Ran a newly created test backend against a separate SQLite backup and copied authorized media. The original installed app and the old QA service were never restarted. The first test used the prior packaged backend. The second used the patched source with the same bundled Python, models and tools. For the second test, incomplete copies of scene, face, transcript and speech checkpoint files were deliberately placed only in the fresh directory. Both tests reported Interrupted before Retry and completed on attempt 2 of the original process row. The second run created exactly one render. Stale retries preserved the finished project.
2. Run `6ae77777ba` found 475 timed words and four scene cuts. YuNet reported a 0.966 face ratio over 59 samples. The clip spans approximately 1:41 to 2:21. The old and patched recoveries produced identical MP4 bytes. SHA-256 is `6d72afb9f795dcd28604ddce2d119a0310d00985e404c0c400b98018d487eb08`. Both faces and highlighted captions were visible in four sampled frames.
3. Rechecked the recovered file and six older exports from `fa29d067a9` and `6cc50a144f`. All seven decoded completely at 1080 × 1920 H.264 yuv420p with AAC stereo 48 kHz and durations from 20.52 to 39.97 s. The largest stream-length difference was 28.03 ms. The recovered clip had 13.31 ms difference. All 21 tested two-second speech windows matched at 0 ms waveform lag. Six unique hashes are expected because the same address was deliberately reprocessed. No source overlap occurred within a project.
4. All seven individual downloads, partial byte reads, three complete archives and three selected archives with metadata passed. A separate actual MP4 was copied under a Hindi filename in a temporary project. Its UTF-8 text, emoji, missing-member response and cleanup passed. A duplicate ZIP member, bad checksum, modified archive bytes, delayed soundtrack and truncated MP4 were correctly rejected.
5. A controlled ten-cut test reduced peak sampled audio displacement from 6.625 ms to 0.125 ms. The first raw frame comparison inserted an extra frame at the beginning of its reference because the first eligible frame had PTS 1. With timestamp passthrough, exactly 1,178 retained frames matched the expected sequence after 500 removed frames. The largest mean grayscale error at 96 × 54 was 0.97 on a 0–255 scale. See [performance report](PERFORMANCE_REPORT.md).
6. Final backend regression result was **248 passed, 1 dependency warning**. TypeScript and ESLint passed. The pytest log is `%LOCALAPPDATA%\ClipForge-Sumit\recovery-tests-1b0a7078-5ad6-4c61-89ab-4b65df0c4d31.log`. No credentialed services, private videos or user projects were used for recovery.

## Locations and rebuild

The existing executable is `%LOCALAPPDATA%\Programs\ClipScout AI\ClipScoutAI.exe`. The default personal export folder is `%USERPROFILE%\Videos\ClipScout AI`. Recovery artifacts are under `%LOCALAPPDATA%\ClipForge-Sumit\QA जाँच dnqdyzfo\Videos\ClipScout AI\Weekly Address The President and First Lady Thank our Troops for their Service (3)`. The video is `clip_001.mp4` and the contact sheet is `metadata\contact_sheets\clip_001.jpg`. Earlier Hindi and mixed-script MP4s are under `samples\phase3\phase5-speech\exports` in the local ClipForge-Sumit folder.

The base Setup is in `release`. Separate recovery Setup and portable ZIP use the suffix `-recovery.1` under `release\recovery-1`. The C# version string remains RC1. See [status](FINAL_PROJECT_STATUS.md) for package verification and limitations.

For developers, use a separate clean build workspace and the [build guide](BUILD_GUIDE.md) for a full build. To reproduce this specific patch, retain the verified original RC1 ZIP and its four documents in the release directory of a separate copy, run the project Python on `scripts/build_recovery.py` with an unused output directory, then verify the new CHECKSUMS.txt. The patch script refuses an existing destination or a different base ZIP. Use `scripts/check_recovery.py --checkout` with the original desktop QA fixture and `scripts/check_cut_sync.py` for the isolated integration checks. No installation or web access is needed for those local fixtures.

[Verification matrix](FINAL_FEATURE_CHECKLIST.md) · [Known issues and remaining work](KNOWN_ISSUES.md)
