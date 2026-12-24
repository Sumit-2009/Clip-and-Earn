# ClipScout AI · Phase 2 report

**22 December 2026 · Windows 11 · Local version**

[Quick Clip kholo](http://localhost:3000) · [Real results dekho](http://localhost:3000/results/0fadf3117e) · [Beginner guide](README-BEGINNER.md)

## Kya bana aur kaise chalana hai

Desktop ke AI Clipper folder mein START-CLIPPER.bat double-click karo. Apna ya authorized YouTube video link paste karke **Generate Clips** ek baar dabao. Live progress wahi dikhegi. Complete hone par actual MP4 grid khulegi. **Open export folder** se local files milengi. Browser band karne par backend chal sakta hai. STOP-CLIPPER.bat app ke verified processes band karta hai. REPAIR-CLIPPER.bat existing installation repair karta hai.

- Quick Clip mein watch, youtu.be aur Shorts links, extra parameters, automatic video details, Paste aur Clear controls hain. Same completed video ke liye existing results khol sakte ho ya nayi batch bana sakte ho.
- Collapsible navigation se My Clips, Projects, History aur Settings khulte hain. History mein existing Autopilot aur Processing queue bhi hain. Manual import Advanced Settings mein hai. Automatic Agent Phase 4 ke liye chhoda hai.
- Advanced Settings mein count ceiling, min/max seconds, 10 category choices including Auto, aspect, resolution, caption preset/language/position, smart crop, tracking, silence removal, device, output folder aur processing quality hain. Preferences browser ke local storage mein save hoti hain. Restore Defaults available hai.
- Default 20–60 seconds, 9:16, 1080×1920 H.264 MP4, AAC, automatic language, animated word highlight, smart crop, tracking, pause removal, High quality aur Auto hardware hain. Video length se 3, 4 ya 5 ka target choose hota hai. Score 45 se neeche ke candidates, overlap aur similar text filter hote hain. Strong moments kam ho toh batch chhoti ho sakti hai. 45 ek local heuristic hai. Score views ki prediction nahi hai.
- Results mein native player, duration, original range, score, selection reason, Edit Clip, Delete Clip, sorting, single MP4, selected ZIP, Download All, Open export folder aur Generate again hain. Delete Clip se listing remove hoti hai aur delivered MP4 disk par rehta hai. Projects mein multi-select aur confirmation hai.
- Processor audio nikalta hai, Whisper word timestamps banata hai, scene motion, loudness, silence, face samples aur transcript features score karta hai. Smart crop low-confidence face track par full frame with blurred background use karta hai. Gaming mode mein facecam region milne par split aur bina region ke full frame fit hota hai. Speaker tracking mouth movement se estimate hoti hai. Long silence ke dono taraf padding rakhi hai. Captioned video frames aur audio ko same interval par cut kiya jata hai.
- Progress mein real jobs ka operation, measured percent, elapsed time, hardware, overall milestones, completed exports aur log details hain. Render estimate reliable data ke baad hi aata hai. Unknown stage time ke liye moving indicator hai. Fast stages polling ke beech complete ho sakte hain. Browser refresh ke baad run ID se job milti hai.

## Phase 1 se kya preserve kiya

Pehle service health, old project, 620 timed words, original 3 MP4, complete decode, ZIP aur individual downloads verify kiye. Existing primary ClipForge code aur Git history par kaam hua. Original MIT attribution, local SQLite database, manual editor, caption presets, local import, previous projects, rendering, hardware selection, queue, backup launchers aur optional AI integrations preserve kiye. Koi naya paid service, user credential, cookie import, publishing ya external deployment add nahi kiya.

- Local Git branch codex/clipscout-phase2 hai. Phase 1 checkpoint 9dad473 hai. Outer workspace ki purani Git changes ko modify nahi kiya. SQLite backup %LOCALAPPDATA%\ClipForge-Sumit\before-phase2-1797954515.db hai.
- Next.js frontend localhost:3000 aur FastAPI 127.0.0.1:8000 par verify hue. Dono listeners loopback-only hain. Launcher alternate port aur existing process ownership check rakhta hai.
- Existing SQLite projects, jobs, clips aur exports tables mein metadata, project ID, source, settings, renders, errors aur paths save hote hain. Existing Autopilot runs.json, per-run logs aur autoclip state bhi reuse hue. Project creation se pehle ki failure ka record Autopilot history mein hai. Local data %LOCALAPPDATA%\ClipForge-Sumit\data mein hai.
- Quick Clip existing detached Autopilot process se API ko drive karta hai. Source ko validated video ID ke saath canonical URL mein badalta hai. Live streams Quick Clip mein wait karte hain jab tak VOD available ho. Fresh source ke liye public metadata aur allowed media hi request hote hain. Completed local download milne par reuse hota hai. Regeneration fresh project aur output folder banati hai. Job retry available audio, visual files aur matching transcription chunks reuse kar sakti hai. Interrupted renders dobara chal sakte hain.
- Intel i7-13650HX, 23.6 GiB usable RAM, RTX 4050 Laptop GPU 6 GB. Whisper Small multilingual ne CUDA int8_float16 use kiya. CPU run mein int8 bhi verify hua. Existing NVENC, x264, streamed audio analysis, chunked transcription aur controlled job lanes preserve kiye. Larger model install nahi kiya. Installation versions PROJECT_STATUS.md ke Phase 1 record mein hain.

## Real YouTube test

[Source video](https://www.youtube.com/watch?v=GsYvgIVEROU) ka [public-domain record Wikimedia Commons par hai](https://commons.wikimedia.org/wiki/File:Weekly_Address-_The_President_and_First_Lady_Thank_our_Troops_for_their_Service_this_Holiday_Season_-_2011.webm). Browser mein short link with time parameter paste kiya. Generate Clips ek baar click kiya. 3-minute recording ka fresh download hua. Original 720p tha. 1080×1920 canvas se original ki detail nahi badhti.

| Measurement | Actual result |
|---|---|
| Autopilot run / project | 0fadf3117e / 6912bd1c98a2 |
| Processing time from runner | 125.2 s total, 98.8 s analysis including retrieval, 26.3 s export and QC |
| Transcript | English, 475 timestamped words, Whisper Small on CUDA |
| Video analysis | 4 scene cuts, 176 candidate windows, 35/36 face survey samples |
| Final outputs | 3 non-overlapping clips, 0 rejected by export QC, NVENC for all three |
| Codec checks | H.264 yuv420p, 1080×1920, AAC stereo 48 kHz, full FFmpeg decode passed |

| File | Original interval in seconds | Video duration | Score | A/V stream duration difference |
|---|---|---|---|---|
| clip_001.mp4 | 105.23–142.06 | 36.84 s | 80.3 | 6.84 ms |
| clip_002.mp4 | 6.44–34.74 | 28.33 s | 71.4 | 28.33 ms |
| clip_003.mp4 | 53.31–89.02 | 35.74 s | 64.7 | 25.74 ms |

Export folder **C:\Users\Sumit\Videos\Clipped Videos\Weekly Address The President and First Lady Thank our Troops for their Service** hai. Source alignment ke liye har output mein 3 windows par original audio se waveform compare kiya. 9 windows mein peak lag 0 ms tha aur correlation 0.983–1.000 thi. Frame samples mein dono speakers, camera position change, white text, dark outline aur active yellow words dikhe. Har frame par speaker correctness certify nahi ki.

## Tests aur evidence

| Test | Result |
|---|---|
| Dashboard aur navigation | Paste, Clear, sidebar collapse/expand, mobile menu, My Clips, Projects, History, Settings, existing project aur editor route khule. Browser console mein inspected session par error ya warning nahi mili. |
| Desktop aur phone | 1366×768, 1440×900, 1536×864 aur 390×844 viewports check kiye. Dashboard, result grid aur phone view ki actual screenshots save ki. |
| URL validation | Existing watch ID, short URL, Shorts shape aur extra parameters verify hue. Lookalike domain, wrong host, credentials, malformed ID aur duplicate v ko HTTP 422 mila. |
| Duplicate handling | Canonical variant ne existing run offer kiya. Concurrent same-source requests ko same running ID mila. |
| Browser progress | Retrieval ke beech refresh, processing details, Continue browsing aur History se same active run reopen hua. Completion par results automatically loaded. |
| Playback aur editing | Browser player 0 se 8.38 s tak advance hua aur Pause chala. Three 1080×1920 assets loaded. Quick Clip modal aur Edit Clip se correct project, 80.3 score aur timeline khuli. |
| Downloads | Browser MP4, two-selected ZIP aur all-three ZIP actual disk files se byte-for-byte match hue. Archive CRC, SHA-256, HTTP range 206, attachment headers aur temporary ZIP cleanup verify hue. |
| Cancellation aur CPU | 575ae7fe29 ko transcription par cancel kiya. Worker cancelled hua. Retry 4590889e38 ne same project 9e79595f2c7c mein CPU int8, 720×720, 20.89 s podcast style clip banaya. Folder Videos\Clipped Videos\Weekly Address Cutting the Deficit and Creating Jobs (2) hai. |
| Restart aur alternate format | Active test 4daba662f5 ko launcher se stop karke restart kiya. Retry c0d93288af same project se 1280×720 AAC/H.264, 32.43 s custom-folder file tak gaya. Output %LOCALAPPDATA%\ClipForge-Sumit\samples\phase2\restart-check mein retained hai. |
| Delete safety | Sirf disposable restart test ke clip aur project par removal API chalayi. Original Phase 1 source aur test MP4 hashes unchanged rahe. QA ke stopped/unavailable attempts ko History se hataya. |
| Failure recovery | Unavailable ID 00000000000 ko YouTube ne unavailable bataya. Retry bhi expected failure raha. Isolated corrupt file rejected hui. Valid permitted recording se replace karke same job retry, 540×960 preview aur 480×852 CPU export pass hue. |
| Silence removal | Real recording ki test copy mein known silent interval banaya. Measured 3.47 s remove hue. 24.53 s file decode pass hui. Cut se pehle aur baad audio lag approx 1 ms aur 0.88 ms tha. |
| Hindi aur mixed speech | Phase 1 ke [Google FLEURS Hindi CC BY 4.0 samples](https://huggingface.co/datasets/google/fleurs) aur English speech switches ko dobara CUDA par transcribe kiya. Hindi 101 words, mixed auto 100 aur Hinglish 100. Har run mein 22 caption pages, max 2 lines. Rendered Devanagari glyphs aur active highlight inspect kiye. Counts accuracy scores nahi hain. |
| Regression | 190 pytest cases passed including 25 new cases. Backend Ruff, frontend ESLint, Next production build aur TypeScript pass hue. Standalone legacy scripts par syntax/undefined-name checks pass hue. SQLite integrity aur original three Phase 1 downloads restart ke baad dobara pass hue. |

[Desktop screenshot](ClipForge/docs/phase-2/ClipScout-dashboard.jpg) · [Results screenshot](ClipForge/docs/phase-2/ClipScout-results.jpg) · [Phone screenshot](ClipForge/docs/phase-2/ClipScout-mobile.jpg)

## Bugs aur remaining limits

- Old Autopilot stop worker ko chhod sakta tha. Ab Quick Clip run ko project aur render jobs se link karke cancel karta hai. Duplicate click, same-ID variants aur mismatched output size checks fix hue. Missing progress field TypeScript check ne pakdi aur fix ke baad build pass hua.
- Initial download speed se misleading whole-job ETA mil raha tha. Ab render estimate tabhi dikhata hai jab timing data milta hai. Retried render jobs ke unreachable API polls bounded hain.
- Intentional failures upar documented hain. Non-blocking FastAPI/OpenTelemetry deprecation warning aur OpenCV target warning aayi. Actual detection aur renders complete hue. Legacy CLI scripts ke unrelated style lint warnings baaki hain.
- Real gameplay + facecam, long multi-hour streams, rapid in-sentence Hinglish, accuracy across noisy accents, true speaker diarization, live DRM/private source, sudden power loss, forced GPU memory exhaustion, full disk aur physical network drop ka full end-to-end verification nahi hua. Split/fallback decision unit tests aur real two-speaker video inspection kiye. Native fullscreen control se video ki width 1536 px tak gayi aur grid size par wapas aayi. In-app browser mein sustained fullscreen playback verify nahi hua. Har advanced option combination ko individually exercise nahi kiya.
- YouTube availability external hai. Blocked media ke liye authorized local import use karo. Video, transcript aur checkpoints local editor aur retry ke liye retain hote hain. Temporary renders aur ZIP alag hain. History remove karne se us run ka results page bhi hata hai.
- Selected file deletion delivered MP4 ka disk backup rakhti hai. User ke projects ya previous exports ko test cleanup mein delete nahi kiya. Browser downloads ki test copies Downloads mein hain.

## Final launch check

START-CLIPPER.bat ne running services reuse ki. Server state unchanged raha, dashboard ne HTTP 200 diya aur health check pass hua. Google Chrome mein ClipScout AI aur Windows Explorer mein correct export folder khula. Browser mein Delete Clip aur do selected projects ke confirmation dialogs check karke Cancel kiya. Teeno saved projects intact rahe.

## Modified files

| Area | Files |
|---|---|
| Backend | backend/app/quick.py, autopilot.py, main.py |
| Pipeline | backend/app/pipeline/media.py, moments.py, process.py, render.py, transcribe.py |
| Orchestration aur Windows | scripts/autoclip.py, scripts/windows.py |
| Tests | backend/tests/test_quick.py, scripts/verify_run.py, scripts/verify_phase2.py |
| UI | frontend/src/app/page.tsx, layout.tsx, globals.css, scout.css, icon.svg, old favicon.ico removed |
| Routes | frontend/src/app ke clips, history, results/[id], projects, projects/[id], settings, autopilot aur new ke page.tsx |
| Shared frontend | frontend/src/components/shell.tsx, advanced.tsx, scout.tsx aur frontend/src/lib/api.ts, scout.ts |
| Documents | README-BEGINNER.md, PROJECT_STATUS.md, PHASE_2_REPORT.md aur docs/phase-2 ki 3 screenshots |

## Phase 3 ki recommendation

Pehle consented Hindi, English aur fast mixed speech par names, numbers, switch points aur word alignment benchmark karo. Phir optional Roman Hindi output, local semantic ranking aur incomplete sentence detection ko current baseline ke saath compare karo. Noisy gameplay aur facecam layout ke liye rights-cleared recordings se framing tests badhao. Phase 3 algorithms aur Phase 4 discovery agent is build mein implement nahi kiye.

