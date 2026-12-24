# ClipScout AI | Personal Windows build

**24 December 2026** · Recovery patch verified in isolation. The existing app and earlier installer are unchanged. The patched package has not been installed or launched on the personal profile.

## Sumit ke liye

- Pehle wala app aur saare personal projects apni jagah par hain. Is pass mein koi running app band ya restart nahi ki gayi. Final check par desktop app open nahi thi.
- Latest fixes alag [recovery folder](release/recovery-1/) mein hain. Jab upgrade karna ho, **ClipScoutAI-Setup-1.0.0-rc.1-recovery.1.exe** hi patched installer hai. Installer unsigned hai. Windows security ko disable mat karo. Normal shortcut ko patch install karne ke baad hi naye fixes milenge.
- Daily use ke liye ClipScout AI shortcut kholo. Apne authorized video ka URL paste karo aur **Generate Clips** dabao. Agar retrieval block ho, Advanced Settings se apni authorized file import karo. Exports ka default folder `C:\Users\Sumit\Videos\ClipScout AI` hai.
- Naye URLs aur optional downloads ke liye internet chahiye. Local speech, editing aur export ke liye paid key ki zarurat nahi hai. Optional YouTube discovery ke liye apni API key aur media approval chahiye.

## Current evidence

| Check | Observed result |
| --- | --- |
| Prior work | 24 modified tracked files plus 35 untracked files backed up before edits. No prior file missing. |
| Tests | 248 passed with one dependency deprecation warning. TypeScript, ESLint and Git whitespace checks passed. |
| Restart recovery | Two independent copies of the real interrupted job completed attempt 2. A stale retry reused the result, preserving the ready project. |
| Video | 39.973 s at 1080 × 1920, H.264/AAC, NVENC. Whisper Small on CUDA produced 475 timed words for the source. |
| Download checks | Seven MP4 exports, three full ZIPs, three selected ZIPs, seven range previews and a separate Hindi filename and metadata test. Six distinct MP4 hashes were expected. |
| Audio | All 21 speech comparisons on finished clips had 0 ms measured lag. Controlled ten-cut test had 0.125 ms maximum sampled lag and 1,178 expected frames. |
| Damaged inputs | Incomplete local caches rebuilt. Delayed audio, truncated MP4 and damaged or duplicate ZIP entries were rejected. |
| New package | 10,034 manifest files verified, seven runtime files equal tested source, unchanged hashes for all others. The embedded ZIP matched the standalone portable ZIP byte for byte. |

The corrected Quality-mode retry took 385.1 s on this run, including 213.9 s to analyze and 171.2 s for export and checks. Concurrent testing and packaging were in progress. The old summary incorrectly counted 27 hours of inactivity. The output of both retries matched by SHA-256.

## Files

- New Setup is [here](release/recovery-1/ClipScoutAI-Setup-1.0.0-rc.1-recovery.1.exe), 1,391,095,013 bytes. SHA-256 `5f6391b48070e3147341d2f9bdc78f4a8022fa0b1d0497196f7c5d91b140a62d`.
- The [portable bundle](release/recovery-1/ClipScoutAI-Portable-1.0.0-rc.1-recovery.1.zip) is 1,391,059,677 bytes. SHA-256 `847fc9a7900867c2718f03009c6906b18c3e040e5b2f155997c8387739b3bf02`. See [package checksums](release/recovery-1/CHECKSUMS.txt).
- Existing installation is `C:\Users\Sumit\AppData\Local\Programs\ClipScout AI\ClipScoutAI.exe`. The original [RC1 installer](release/ClipScoutAI-Setup-1.0.0-rc.1.exe) remains available.
- Recovery sample is `C:\Users\Sumit\AppData\Local\ClipForge-Sumit\QA जाँच dnqdyzfo\Videos\ClipScout AI\Weekly Address The President and First Lady Thank our Troops for their Service (3)\clip_001.mp4`.
- Source backup is `C:\Users\Sumit\AppData\Local\ClipForge-Sumit\before-recovery-1798097470.zip`. This backup covers the working changes. SQLite and user videos stay in their separate original locations.

## Open checks

Patched Setup execution, a second computer, reboot, startup registration, full tray lifecycle, uninstallation, live discovery with credentials and a real GPU memory failure remain unverified. The earlier HTTP 403 was respected. The dashboard was preserved. Earlier UI screenshots are under `%LOCALAPPDATA%\ClipForge-Sumit\QA Desktop टेस्ट`. No fresh personal session was opened during the recovery pass.

See [Phase 5 report](PHASE_5_REPORT.md), [verification matrix](FINAL_FEATURE_CHECKLIST.md), [measurements](PERFORMANCE_REPORT.md), [known issues](KNOWN_ISSUES.md) and [build guide](BUILD_GUIDE.md).
