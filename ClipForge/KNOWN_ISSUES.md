# Known issues and safe recovery

Last checked 24 December 2026 on the personal Windows laptop.

## Using the app

- **If a YouTube source fails**, check access and permissions. One permitted URL downloaded. Another returned HTTP 403. A local copy of the second authorized source succeeded. Use Advanced Settings to import your own file when permitted. No cookie import, sign-in workaround or DRM bypass was used.
- **If a job is interrupted**, open History and retry once. Recovery starts from completed files and available speech chunks. An interrupted encode can require another render in a new folder. A completed retry can be reopened without starting a duplicate. The fixes are in the recovery build. The existing installation still runs the prior RC.
- **If speech looks wrong**, review names, Indian terms, overlapping voices and mixed-language phrases before sharing. The earlier Hindi and mixed-language samples showed transcription and transliteration errors. Devanagari glyph rendering and accurate speech recognition are separate checks.
- **If CPU use is high**, let one project complete before benchmarking. A cold model load, simultaneous checks, disk I/O and competing workloads can add minutes. The hardware fallback test covered CUDA unavailability. Actual GPU exhaustion and hardware failure remain untested.
- **If the view is wide**, low-confidence and multiple-speaker scenes may use the complete frame on a blurred background. The recovered address kept both speakers visible. This run does not establish reliable speaker identification in every scene.
- Recovery validates the finished MP4 and its audio timing. Container durations and sample matches alone do not establish perfect lip sync for every frame. One historical project has render tracks but no complete face survey. Its already-exported clips were left intact.
- A legacy progress line can mention compatible timestamps based on file presence before checking whether a transcript parses. The final analysis flag and model log establish whether transcription was actually reused.
- Temporary QA runs use unique folders under `%LOCALAPPDATA%\ClipForge-Sumit`. They intentionally keep their outputs separate from personal projects. One old QA staging folder remained after automatic approval review declined its deletion in the earlier session. That review did not give a more specific reason in the available history. No retry of that deletion was made.

## Release limits

This is a private unsigned Windows x64 release candidate. No production certification, signing certificate, second clean laptop, reboot, physical DPI sweep, Windows login launch, uninstaller, full tray lifecycle or destructive storage cleanup was tested here. Do not bypass Windows security prompts. WebView2 and .NET Framework are required. The release ZIP and installed app use the same per-user data when launched normally. Do not run both.

The recovery build deliberately reuses the RC1 shell. Its Windows version label still says RC1. Identify the patched files by the `recovery-1` folder, `-recovery.1` filename and that folder’s checksum manifest. The existing installation and the original installer were left unchanged. No live user process was stopped or restarted. Restart recovery was tested with a fresh backend reading an isolated copy of the interrupted QA database. Windows boot recovery and installation of the patch over the live app remain unverified.

No credentials were supplied for live YouTube discovery or optional external language models. The optional model downloader’s interruption and resume path was not exercised on this run. No automatic publishing was enabled. No personal media was sent to an AI service.

## Diagnostic warnings

The installed OpenCV build logged a target-selection warning. YuNet still returned detections and completed render tracks. FastAPI imports a deprecated OpenTelemetry interface in this environment. The regression tests surfaced that warning without an error. Review both on the next dependency upgrade.
