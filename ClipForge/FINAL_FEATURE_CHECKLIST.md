# ClipScout AI verification matrix

Updated 24 December 2026. “Earlier” means the recorded Phase 5 QA session on 23 December. “Current” means this recovery pass. A component check does not establish full product acceptance.

| Area | Result | Evidence and scope |
| --- | --- | --- |
| Preserve workspace | Current pass | 24 tracked modifications and 35 untracked files archived before edits. ZIP integrity and contents compared. No Git reset, checkout, staging or commit. |
| Per-user Windows installer | Earlier pass | Existing personal and QA installs, setup logs and icons. Native Unicode shortcut fix. Final prior verification at 09:16. |
| Original release | Current pass | Six SHA-256 matches and all 10,035 portable ZIP entries passed CRC. |
| Windows host and first launch | Earlier pass | Native window screenshot, loopback health and production standalone UI. Current session inspected the already running original. |
| Multiple instances, tray, login, reboot, repair and uninstall | Partial | Startup guard and tray implementation present. Earlier setup repaired files. No second installation, logon, physical restart or destructive teardown during recovery. |
| UI layout and playback | Earlier pass | Quick Clip, Settings and Agent checks at 1366, 1536, 1920 and 2560 widths, browser playback and downloads. No errors logged on the successful rerun. Physical monitor scaling unverified. |
| Frontend build checks | Current pass | TypeScript no-emit check and ESLint on source exited successfully. No UI code was changed. |
| Backend and persistence | Current pass | SQLite integrity, copied historic projects, API readiness on fresh loopback ports, archive cleanup and retry on the original process row. |
| Supported URL handling | Partial | Earlier real download for GsYvgIVEROU. V1fA9-SryzY returned HTTP 403. Its authorized local copy completed. Current recovery did not request either URL. |
| Local source and audio analysis | Current pass | Cached source read locally, audio analysis reused, incomplete scene results rebuilt. No duplicate network request required. |
| Transcription | Current pass | Whisper Small on CUDA int8_float16. Recovered speech had 475 timed words. Historical second speech had 620. Truncated JSON and partial UTF-8 were tested. |
| Hindi, Roman Hinglish and mixed scripts | Partial | Earlier natural speech MP4s, observed spelling errors, current Unicode checkpoint, directory, title, emoji, filename and metadata regressions. |
| Local scoring and clip selection | Current pass | Two public speech sources, non-overlapping timestamps within each job. Completed retry reproduced a previously exported moment from the same source by design. |
| Full range of video categories | Untested here | No new gaming, podcast, vlog, interview or long livestream benchmarks. |
| Optional Qwen, Ollama and cloud review | Partial | Local options preserved. The recovery job used rules. No cloud AI or paid credentials exercised. |
| Automatic Agent | Partial | Earlier approval checks, queue lifecycle and successful three-clip local run. Fresh API search, long unattended operation and login activation remain unverified. |
| Original and modified renderer | Current pass | 1080 × 1920 H.264, AAC 48 kHz stereo, full FFmpeg decode, contact sheet, sampled voice alignment and source time checks. |
| Tracking and captions | Current pass on speech | YuNet face presence at 96.6% of 59 samples on the recovered run. Both faces visible, two-line captions and yellow word emphasis visible. No claim of perfect speaker tracking. |
| CPU, GPU and fallback | Partial | Earlier CPU int8, libx264 and CUDA-unavailable fallback. Current GPU Whisper and NVENC render. No forced physical GPU failure or real out-of-memory test. |
| Silence edits | Current controlled pass | Ten defined cuts over speech, normalized audio, 11 aligned spans. The exercise tests edit timing independently of automatic silence detection. |
| Individual MP4s | Current pass | Seven output files across three projects, six distinct hashes. HTTP range bytes, Content-Range, attachments, dimensions, audio, duration and SHA-256. |
| Download All and selected ZIP | Current pass | Three complete and three selected archives, exact membership, CRC, per-file hashes and UTF-8 text. Missing selection returned 404 and unfinished run returned 409. |
| Corruption rejection | Current pass | Delayed audio, a half-truncated MP4, modified ZIP bytes, mismatched hash, duplicate archive member and overlapping edit intervals rejected. |
| Retry and cancellation | Current pass within scope | Startup identified the stale process, Retry completed attempt 2. Repeated stale requests reused the finished run and project. Concurrent retry and queued cancellation covered by tests. No cancellation of personal processing. |
| Storage and protection | Partial | Safe test copies, isolated exports, no temporary ZIP remaining, earlier settings protection and migration tests. Live user file cleanup, low disk and storage relocation were not exercised. |
| Connectivity and publishing | Local operation verified | Isolated backend used loopback and packaged model. Discovery needs a key. No auto-publish or media upload was requested or performed. |
| Distribution | Personal testing only | Unsigned. No independent clean-PC install, signing or public redistribution review. |

See [Phase 5 evidence](PHASE_5_REPORT.md), [timing measurements](PERFORMANCE_REPORT.md) and [known issues](KNOWN_ISSUES.md).
