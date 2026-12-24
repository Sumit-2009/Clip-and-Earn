# ClipScout AI · Phase 3

**23 December 2026 · [ClipScout AI kholo](http://localhost:3000) · [3 verified MP4 dekho](http://localhost:3000/results/15be8c041a) · [Full Phase 3 report](PHASE_3_REPORT.md)**

Desktop ke AI Clipper folder mein START-CLIPPER.bat double-click karo. Apne authorized video ka YouTube link Quick Clip mein paste karke Generate Clips dabao. Purani video ke liye existing results ya Generate again available hai. Default exports **C:\Users\Sumit\Videos\Clipped Videos** mein milenge.

- Phase 2 dashboard, projects, editor aur Windows launchers retain kiye. Ab local Qwen3 1.7B Q4_K_M reviewer CPU par aur Faster Whisper Small CUDA aur NVENC RTX 4050 par chalte hain. Local model unavailable ho toh automatic local scoring available hai. GPU unavailable hone par CPU int8 fallback test hua.
- Balanced profile aur Auto recommended hain. Transcript, audio aur visual cues se ranked non-overlapping clips, stacked two-speaker framing, optional zoom, seven caption styles, Roman Hinglish, score details aur metadata ZIP milte hain. Cloud review optional aur default off hai.
- Final Chrome run mein existing authorized sample aur cached transcript par 179 candidates aur 7 AI reviews se 65.7 s mein 3 MP4 bane. 1080×1920 H.264, AAC, active captions, playback, A/V sync aur downloads verify kiye. 229 backend tests pass hue. Report mein isolated CPU/GPU checks aur repeated-source test bhi hain.
- Hindi recognition aur Roman spelling galat ho sakte hain. Spoken language translation setting nahi hai. Face tracking, laughter aur reactions estimates hain. Real gaming, live creator interviews, vlogs, natural Hindi/Hinglish conversations, multi-hour videos aur fresh YouTube download Phase 3 mein unverified hain. Automatic agent aur publishing implement nahi kiye.
- Purani files, projects aur exports preserve kiye. Verified run ke folder ka naam “Weekly Address The President and First Lady Thank our Troops for their Service (5)” hai. QA ke dauran same source ke earlier versions bhi retained hain.

## Phase 2 ka original record

**22 December 2026 · Windows laptop par local Quick Clip test pass hua.**

[Dashboard](http://localhost:3000) · [3 naye sample clips](http://localhost:3000/results/0fadf3117e) · [Beginner guide](README-BEGINNER.md) · [Phase 2 report aur sab test details](PHASE_2_REPORT.md)

- Phase 1 ke Git checkpoint 9dad473 se codex/clipscout-phase2 branch banayi. SQLite backup %LOCALAPPDATA%\ClipForge-Sumit\before-phase2-1797954515.db mein rakha. Original working tree ke pehle se maujood changes chhuye nahi.
- Purane Next.js, FastAPI, SQLite, Autopilot, editing aur render pipeline ab Quick Clip ke saath kaam karte hain. Paid key ki zarurat nahi hai. Automatic publishing aur source discovery off hain.
- Ek naya authorized YouTube link paste karke Generate Clips ek baar click kiya. 720p recording se 125.2 seconds mein 3 alag MP4 bane. 1080×1920 H.264, AAC stereo, word highlights aur speaker framing verify ki. Original 720p ki detail hi available hai.
- Laptop par RTX 4050, Whisper Small multilingual CUDA int8_float16 aur NVENC chala. Alag real run mein CPU int8 aur x264 bhi check kiye. Recommended settings Auto, High aur 20–60 seconds hain.
- 190 backend tests, production build, lint, downloads, browser playback, cancellation, failed job retry aur restart tests pass hue. [Report](PHASE_2_REPORT.md) mein changed files, samples, screen captures, remaining gaps aur Phase 3 recommendations hain.
- Limitations mein noisy Hinglish, active speaker ki visual estimate, real game facecam accuracy, multi-hour video aur network failure ke saare cases aate hain. Inke liye guarantee nahi hai.

## Phase 1 ka original record

Neeche Phase 1 ki history hai. Current UI, current results aur next steps ke liye upar diya Phase 2 report use karo.

# ClipForge Windows • Phase 1

**22 December 2026 | Local installation and YouTube-to-MP4 test passed**

App [localhost:3000](http://localhost:3000) par chala hai. [Sample run](http://localhost:3000/autopilot?run=08c6989bd5) mein teen finished clips hain. Start aur common errors ke liye [beginner guide](README-BEGINNER.md) padho.

## 1. Laptop par kya mila

| Component | Observed |
|---|---|
| OS | Windows 11 Home Single Language, 10.0.26300, AMD64 |
| CPU | Intel Core i7-13650HX, 14 physical cores, 20 logical processors |
| RAM | 23.6 GiB usable, shuru mein lagbhag 9.65 GiB available, app check ke time 8.7 GiB |
| Graphics | Intel UHD Graphics aur NVIDIA GeForce RTX 4050 Laptop GPU |
| Dedicated VRAM | 6,141 MiB via nvidia-smi. Windows CIM ka 32-bit memory field under-report kar raha tha. |
| GPU runtime | Driver 610.91, reported CUDA driver capability 13.3, compute capability 8.9. Actual inference CTranslate2 aur CUDA 12 libraries par chala. |
| Free disk | Start par C drive 140.13 GiB aur D drive 69.97 GiB. App check ke waqt C par 137.8 GiB. |

## 2. Installation

Existing tools reuse kiye. Koi global Python, Node ya driver replace nahi kiya. Project ka isolated runtime `%LOCALAPPDATA%\ClipForge-Sumit` mein rakha hai taaki source folder ke OneDrive sync mein video, database aur model na jaayen.

| Layer | Versions |
|---|---|
| Development | Git 2.56.0.windows.1, PowerShell 7.7.0, uv 0.12.23, Python 3.13.15. Installed Python 3.12.15 aur 3.14.7 unchanged. |
| Frontend | Node 24.19.0, npm 11.17.0, Next.js 16.4.6, React / React DOM 19.3.0, Tailwind 4.3.3, TypeScript 5.9.3, ESLint 9.39.5. Full lockfile `frontend/package-lock.json`. |
| API | FastAPI 0.164.0, Uvicorn 0.54.0, python-multipart 0.0.34, Pydantic 2.14.3, HTTPX 0.28.1, psutil 7.2.2. Anthropic SDK 2.10.0 installed per upstream, provider off. |
| Audio / video | [Gyan FFmpeg and FFprobe](https://www.gyan.dev/ffmpeg/builds/) 9.1 Essentials, SHA-256 checked. yt-dlp 2026.10.26, PyAV 16.1.0. |
| ML | faster-whisper 1.2.1, CTranslate2 4.9.0, OpenCV headless 5.1.0.95, NumPy 2.5.5, ONNX Runtime 1.32.0, huggingface-hub 2.8.0. Bundled YuNet ONNX verified. |
| NVIDIA | cuBLAS 12.9.2.10 and NVRTC 12.9.86. NVENC, Intel QSV and libx264 passed encoder probes. AMD AMF unavailable. |
| Model | [Systran faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120), multilingual. Weights 483,546,902 bytes. Pinned checksums in `scripts/windows.py`. |
| Tests | pytest 9.2.0, Ruff 0.17.5. Separate QA environment used espeakng-loader 0.2.4. |

## 3. Source aur architecture

[Primary ClipForge](https://github.com/druvemedia/clipforge/tree/62bda5f8cdc2ad62cad35e6de5e4c420ab9eadec) ke MIT source par kaam hua. README, setup, start, stop, dependency pins, pipeline, routes aur tests inspect kiye. License aur third-party notices retained hain. Original main working tree mein 105 tracked deletions thi. Unhe restore ya discard kiye bina `ClipForge` mein linked Git worktree aur `codex/windows-phase1` branch banayi. Main folder ki hidden `.git` directory bhi rakhna.

[Secondary reference](https://github.com/kannu74/ClipForge/tree/31e6c1fecb86713603a8829b9325a7dc57409b22) mein general source license nahi mila. Hindi fonts, language switching, reaction keywords aur audio peaks ko study kiya. Uska source ya assets copy nahi kiye.

- Existing Next.js UI mein Dashboard aur Autopilot se Generate Clips start hota hai. Original editor, queue, projects aur library retained hain.
- FastAPI localhost API par SQLite WAL database aur analysis, render, preview workers manage karta hai. Dono processes sirf 127.0.0.1 par listen karte hain. Browser access local UI origin tak restricted hai.
- yt-dlp source leta hai. FFprobe metadata padhta hai. FFmpeg speech ko 16 kHz mono mein convert karta hai. Whisper word timestamps aur transcript deta hai.
- Scoring mein transcript, loudness, motion, scene cuts aur reaction phrases use hote hain. Similar topics aur overlapping cuts filter hote hain. Score views ki guarantee nahi hai.
- YuNet face detection aur mouth motion se crop track banta hai. FFmpeg animated ASS captions burn karta hai. Local QC duration, codecs, silence, black frames aur decode errors check karta hai.
- Database, source, proxy, audio aur transcript retry aur re-edit ke liye local data folder mein rehte hain. Finished MP4 `%USERPROFILE%\Videos\Clipped Videos` mein milte hain. Editor library aur Autopilot same-volume hard links use kar sakte hain.

## 4. Actual test evidence

Browser mein [authorized public-domain speech](https://www.youtube.com/watch?v=V1fA9-SryzY) ka URL paste karke **Generate Clips** click kiya. [Wikimedia Commons record](https://commons.wikimedia.org/wiki/File:Weekly_Address-_Cutting_the_Deficit_and_Creating_Jobs.webm) mein source aur public-domain designation hai. Video directly YouTube se aaya. Browser cookies, login aur paid APIs use nahi hue. Downloaded source 1280×720, 222 seconds tha.

Run `08c6989bd5`, project `c101809bf7a0`. Total 149.3 s, analysis including network 120.9 s, export plus QC 28.4 s. Network speed ke hisaab se ye time badlega. GPU transcription 10.1 s mein complete hua. 620 timestamped words, 41 sentences, 6 energy peaks, 4 scene cuts aur 257 candidates mile. 3 distinct non-overlapping intervals export hue. Koi QC rejection nahi hua.

| MP4 | Source seconds | FFprobe video length | Audio/video duration difference | Tracking samples with face |
|---|---|---|---|---|
| clip_001.mp4 | 130.94–163.37 | 32.432 s | 2.43 ms | 162/162 |
| clip_002.mp4 | 15.92–45.49 | 29.596 s | 30.26 ms | 148/148 |
| clip_003.mp4 | 68.24–107.32 | 39.106 s | 27.77 ms | 195/195 |

**Output folder**
`C:\Users\Sumit\Videos\Clipped Videos\Weekly Address Cutting the Deficit and Creating Jobs`

- Teenon MP4 1080×1920, 9:16, 29.97 fps, H.264 NVENC, yuv420p, AAC 48 kHz stereo hain. FFmpeg full decode passed. Har clip ke start, middle aur end ke paas audio waveform source se compare kiya. Nine checks mein measured offset 0 ms, correlation 0.973–0.999. Frame-by-frame lip sync manually rate nahi kiya.
- Face survey mein 35/36 samples positive. Crop position speaker ke saath badli. Extracted frame pairs mein changing yellow highlights aur white captions dikhte hain. Watermark off hai.
- Browser preview playback 2.41 se 6.97 seconds tak advance hua, video error nahi tha. Dashboard, run aur preview console checks mein errors nahi mile. UI se individual MP4 aur ZIP download ki. HTTP range 206, individual SHA-256 aur ZIP ke teeno file hashes original se match hue. Test downloads `Downloads\clip_001.mp4` aur `Downloads\Clips-08c6989bd5.zip` hain.
- SQLite integrity check OK. Processing ke baad render temp, source .part aur on-demand ZIP files nahi bachi. Cache data deliberately preserved hai. Logs aur verification results `%LOCALAPPDATA%\ClipForge-Sumit\logs` mein hain.
- Isolated local test mein truncated MP4 par job fail hui. Valid 51-second copy rakh kar same job Retry ki. Attempt 2 par 160 words, one clip, 540×960 NVENC preview aur separate libx264 CPU export pass hua. Test folder cleanup bhi pass hua.
- Missing cuBLAS ke saath separate environment mein automatic CPU int8 fallback ne real 10-second speech transcribe ki. Production run CUDA int8_float16 par hua.
- Hindi speech ke liye [Google FLEURS, CC BY 4.0](https://huggingface.co/datasets/google/fleurs) ke Hindi test samples 1766, 1784, 1718 ko concatenate/resample kiya. Hindi aur English speech segments ko jodkar mixed test kiya. Final Hindi pass mein 100 timestamped words, mixed mein auto aur Hinglish dono par 99 words aaye. Hindi text visible tha. Word count accuracy score nahi hai.
- Double launch par same process IDs reuse hue. 3000 aur 8000 busy rakhne par 3001 aur 8001 par startup aur correct CORS response mila. Stop ke baad dono unrelated test listeners active rahe. Repair ne dependencies recheck, model verification aur frontend rebuild kiya. Default ports par restart ke baad exports aur hashes intact mile.
- **165 tests passed**. Ruff, npm lint, Next production build, TypeScript aur uv dependency checks passed. `scripts/verify_run.py` aur `scripts/verify_retry.py` real media integration checks ke liye hain.

## 5. Limitations aur untested cases

- Hindi names, spelling aur kuch words galat aaye. Artificial eSpeak Hindi voice ka transcript unreliable tha. Natural Hindi aur English sample switches chale, lekin fast same-sentence Hinglish, noisy gaming, accents aur slang ka reliable accuracy benchmark nahi hua. Roman Hindi output guaranteed nahi hai.
- Single-speaker face tracking verified hai. Multiple simultaneous speakers ka switching, audio diarization, long livestreams aur real gameplay footage verify nahi kiye. Audio speaker identity recognition present nahi hai.
- Broken local input ka queue Retry test hua. Failed Autopilot run ke Retry button, actual GPU out-of-memory aur mid-encode NVENC failure ko deliberately trigger nahi kiya. Multiple machines aur clean Windows reinstall test nahi hue.
- Mixed-language changes ke baad isolated English local pipeline aur Hindi/mixed tests repeat kiye. Original YouTube MP4 files ko overwrite nahi kiya. Individual video quality editorial judgement se check karna padega.
- FastAPI dependency ka OpenTelemetry deprecation warning aur OpenCV graph target warning dikhe. Dono ke baad processing complete hui. Automatic approval review ne extra QA environment folders ka recursive cleanup policy ke basis par block kiya. `qa` aur `qa-data` local runtime mein reh gaye. Production `venv` alag hai.

## 6. Bugs aur fixes

| Problem | Fix |
|---|---|
| Old stop script port par milne wale unrelated Python/Node process ko kill kar sakta tha | Launcher PID, creation time aur absolute script path verify karta hai. Duplicate launcher actions lock kiye. |
| Re-export purani batch replace kar sakta tha | Naya numbered folder aur unique MP4 names. Editor bhi existing file ki copy preserve karta hai. |
| Hardcoded ports aur OneDrive workspace mein state | Runtime paths LocalAppData mein, API port ke saath frontend build aur local CORS configured. |
| Missing CUDA DLL ke baad repeated model attempts hang hue | DLL preflight, retained handles, smaller batches aur CPU fallback. |
| PyAV 19.1.0 mein Whisper file decoder ka metadata_errors argument reject hua | Compatible PyAV 16.1.0 pin karke direct speech decoding repeat ki. |
| English-only scoring aur mixed segment skip | Hindi/Hinglish phrases, punctuation, Windows Nirmala UI, short speech windows aur repeated-token control. |
| Temporary test DB worker ke paas open thi | Integration test child process exit ke baad temporary directory cleanup hota hai. |

## 7. Missing features

High-confidence Roman Hinglish, real audio speaker separation, verified game-specific events aur perfect caption correction pending hain. Existing Autopilot user ke diye source par kaam karta hai. Niche discovery, rights automation aur persistent cross-video duplicate detection Phase 1 mein implement nahi kiye. Automatic publishing disabled hai.

## 8. Recommended settings

Whisper **Auto → Small multilingual**, GPU **int8_float16**, batch size 3, CPU fallback **int8**, 6 CPU threads, one export at a time aur **NVENC Auto** rakho. Charger connect rakho. Paid AI provider off rakho. Large model default mein download nahi kiya. 3–5 fresh cuts target hain. Enough different moments na milne par kam clips aayengi.

## 9. Phase 2 recommendation

1. Apne authorized Hindi, Hinglish aur gaming samples par word errors, timing aur highlight quality measure karo. Phir model upgrade ka decision lo.
2. Existing job queue ke saamne approved sources ki registry add karo. Har source ke saath owner, permission evidence, permitted use aur expiry store karo. Unclear permission par processing skip karo.
3. Source ID, content fingerprint aur transcript similarity se repeat jobs aur duplicate moments roko. Local audit history, disk limits aur consent-based scheduling rakho. Publishing off rakho.
