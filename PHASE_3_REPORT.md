# ClipScout AI · Phase 3

23 December 2026 · Local Windows build · [Dashboard](http://localhost:3000) · [Verified results](http://localhost:3000/results/15be8c041a)

## Kaise use karna hai

Desktop ke AI Clipper folder mein **START-CLIPPER.bat** double-click karo. Quick Clip mein aisa YouTube link paste karo jise access aur edit karne ki permission tumhare paas hai. **Generate Clips** dabao. Agar video pehle process ho chuki hai, existing clips khol sakte ho ya **Generate again** kar sakte ho. Advanced Settings optional hain. **Edit Clip** se words aur framing check kar sakte ho. **Download All** ke saath **Include text in ZIP** chuno agar titles aur hashtags bhi chahiye.

Local AI, Balanced, Auto Detect, original script, Viral Bold, smart crop aur GPU Auto recommended hain. Hindi ko Roman mein dikhane ke liye Caption text mein Roman Hinglish chuno. Spoken language ka matlab recognition hint hai. English select karne se Hindi ka translation nahi hota. Agar naam galat aaye, Caption details & vocabulary mein har line par ek replacement likho, jaise pubg=PUBG. Dictionary exact single words ke liye hai. Original transcript ki timing preserve hoti hai.

## Laptop, storage aur models

| Item | Audit ya actual test |
|---|---|
| Windows | 11 Home Single Language 10.0.26300, x64 |
| CPU | Intel Core i7-13650HX, 14 physical cores, 20 logical processors |
| RAM aur disk | 23.6 GiB usable, audit ke waqt 12.86 GiB available. C drive par 137.9 GiB free |
| GPU | NVIDIA RTX 4050 Laptop, 6,141 MiB VRAM. Audit mein 5,920 MiB free. Driver 610.91 |
| Speech | Pehle se installed multilingual Faster Whisper Small. model.bin 483,546,902 bytes. CUDA int8_float16, CPU fallback int8 |
| Face detection | Existing OpenCV YuNet ONNX 232,589 bytes |
| Local reviewer | [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B), [Unsloth Q4_K_M GGUF](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF) 1,107,409,472 bytes. Apache 2.0. CPU par 6 threads, ek request, 4,096-token context |
| Local runtime | [llama.cpp b13638](https://github.com/ggml-org/llama.cpp/releases/tag/b13638) Windows x64 CPU package 27,764,963 bytes. MIT. Package aur GGUF SHA-256 match kiye. Partial download ke baad byte ranges se complete kiya |
| Existing tools | Python 3.13.15, Faster Whisper 1.2.1, CTranslate2 4.9.0, OpenCV 5.1.0, FFmpeg/FFprobe 9.1, FastAPI 0.164.0, Next.js 16.4.6, React 19.3.0 |
| Browser QA | Chrome ka isolated profile aur QA-only playwright-core 1.55.0. Is package ki app ko runtime par zarurat nahi hai |

Models aur database ka root **%LOCALAPPDATA%\ClipForge-Sumit** hai. Optional Qwen file data\models\scout mein hai. Portable server llama-b13638 mein hai. System-wide Ollama install nahi kiya. Laptop ki 6 GB VRAM speech aur encoding ke liye rakhi. Review ke waqt kam se kam 3 GiB available RAM aur 4 logical processors check hote hain. CPU reviewer ka temporary server loopback aur session key use karta hai. Review ke baad server band hota hai.

## Engine kaise select karta hai

1. Existing Next.js dashboard, FastAPI, Autopilot, SQLite, source importer, Whisper, FFmpeg, editor, preview, history aur download flow retain kiye. Phase 2 Git checkpoint **ff30e0c**, branch **codex/clipscout-phase3**. SQLite snapshot **%LOCALAPPDATA%\ClipForge-Sumit\before-phase3-1797992139.db** mein hai. Purane projects aur exports rakhe hain.
2. Transcript ke sentence boundaries, pauses, question markers, reactions, setup aur endings ko source ke word times se map kiya. Analysis har 180 seconds par naya window start karta hai. Candidates agle window mein maximum duration tak continue kar sakte hain. Quiet point ya scene cut sirf word gap mein use hota hai. Default 20–60 s, maximum 5. Repeated opening fillers ko skip karna optional hai. Mid-sentence words delete nahi kiye jaate.
3. Audio mein 100 ms energy measurements, jumps, local noise floor, silence, short bursts aur speech pace dekhe. Video mein frame differences, motion, cuts, face count aur sampled subject movement dekhe. Fast, Balanced aur Quality mein 1, 2 aur 4 fps survey, alag face budgets, ASR beam settings aur 4, 8 aur 15 tak shortlist entries hain. Bahut lambe sources mein keyframe path bhi hai. 600 s ke aas-paas quiet boundaries par ASR chunks aur recovery checkpoints hain.
4. Default nine weights neeche hain. Quick API ka optional weights map 100 tak add hona chahiye. Category ke baad weights dobara normalize hote hain. Gaming mein action, comedy mein payoff, interview mein answer context aur educational mein clarity par extra weight milta hai. Weak category evidence par general profile use hota hai. Manual override bhi hai.
5. Local Qwen sirf shortlist ke transcript aur adjacent context ko dekhta hai. Output mein verified sentence IDs plus exact milliseconds, hook/context/payoff ke 0–4 grades, headline ka sentence ID aur optional earlier event reference allowed hain. Extra fields, invalid grades aur invented references reject hote hain. Valid review un teen components mein 32% contribute karta hai. Exact speech excerpts se title, alternative, hook, description aur local hashtags bante hain. Text mein aayi instructions ko execute karne ka koi tool nahi diya gaya.
6. Reviewer fail ho toh existing local engine ke signals par processing continue hoti hai. Base numeric feature error ke liye timing, audio aur visual evidence ka simple fallback hai. Local Ollama model optional hai. Advanced mein explicitly OpenAI select karne par sirf selected transcript excerpts aur thoda surrounding text bheja ja sakta hai. Browser reload par cloud selection reset hoti hai. Tests mein cloud use nahi hua. App ne auto-publish nahi kiya.
7. Score ko 0–100 mein clamp kiya. Missing setup, incomplete endings, repeated lines, intro, outro, promo, possible noise, silence aur weak ASR confidence par penalties lagti hain. 90+ Exceptional, 80+ Strong, 70+ Good, 60+ Moderate. 60 se neeche automatic export se exclude hota hai. Score internal quality ranking hai. Views ki guarantee nahi hai.
8. Global selection mein source overlap, same peak, short repeated phrases, last line, topic words, audio envelopes aur validated model repeat indications compare hote hain. Model ki repeat judgment ke liye shared content bhi check kiya. Similarity har baar sahi nahi hogi. Model references apne review group ke andar hi compare hote hain. Global checks deterministic hain. Per-project candidates.jsonl mein timings, transcript, evidence, confidence, penalties aur scores inspect kar sakte ho.

| Component | Weight |
|---|---:|
| Opening hook | 20% |
| Entertainment and emotion cues | 15% |
| Context | 15% |
| Curiosity | 10% |
| Story and payoff | 10% |
| Visual engagement | 10% |
| Audio clarity | 5% |
| Standalone meaning | 10% |
| Ending | 5% |

## Editing aur captions

- YuNet faces, mouth-region motion, speaker-change delay, scene resets aur camera speed limit use hote hain. Do stable, separated participants fit hon toh stacked view available hai. Low confidence par poora frame blurred background ke saath aata hai. Existing game facecam and gameplay layout preserved hai.
- Smart editing mein cautious 1.06x zoom ke liye peak aur reaction evidence ke saath safe single face chahiye. Loudness target −14 LUFS, peak target −1.5 dBTP. Optional gentle noise reduction, opening quote aur repeated opening fillers default off hain. Music ya memes add nahi hote.
- Long dead air trim mein speech, breathing margin, question aur reaction ke aas-paas ki pauses preserve karne ke guards hain. Gaming aur speech ke bina auto trim skip hota hai. Captions, hook, tracking aur zoom original time par compose hote hain. Phir same cut intervals video aur audio dono par lagte hain. Output time map render result mein store hota hai.
- Viral Bold, Minimal Clean, Karaoke Highlight, Gaming Impact, Podcast Professional, Hindi Bold aur Cinematic presets ke saath legacy styles bhi hain. ASS/libass burn-in, maximum do lines, six-word limit, mobile margins, active word, keyword pop, color, font size, position aur animation strength controls hain. Minimal aur Cinematic jaanbujh kar quieter styles hain. Devanagari par Nirmala UI use hota hai.
- Compatible completed projects se source, audio analysis, visual survey, proxy aur transcript reuse hote hain. Matching shortlist aur prompt ke liye validated Qwen review cache bhi hai. Whisper chunk recovery language, model, boundaries aur profile check karti hai. User ke purane outputs overwrite nahi hote.

## Real output

[Source YouTube address](https://www.youtube.com/watch?v=GsYvgIVEROU) ka [public-domain record](https://commons.wikimedia.org/wiki/File:Weekly_Address-_The_President_and_First_Lady_Thank_our_Troops_for_their_Service_this_Holiday_Season_-_2011.webm) hai. Phase 3 mein pehle se authorized local copy use hui. Naya network download test nahi hua. Original 720p hai. 1080×1920 canvas additional source detail nahi banata.

**Run 15be8c041a** · project **0f63c1760400** · 475 timed tokens · 179 candidates · 7 model reviews · 3 MP4. Chrome mein link enter karke Generate again ek baar click kiya. Page refresh ke baad job continue hua. 65.7 s total mein 38.3 s analysis aur 27.3 s exports the. Is run mein Whisper cache hit tha. Ranking aur review 35.5 s the.

**C:\Users\Sumit\Videos\Clipped Videos\Weekly Address The President and First Lady Thank our Troops for their Service (5)**

| File | Original seconds | Output seconds | Score | Audio/video length difference |
|---|---|---:|---:|---:|
| clip_001.mp4 | 101.98–132.58 | 30.63 | 88.1 | 30.63 ms |
| clip_002.mp4 | 6.57–34.57 | 28.03 | 72.5 | 28.03 ms |
| clip_003.mp4 | 60.44–88.89 | 28.46 | 72.0 | 11.79 ms |

FFprobe aur full decode se H.264 yuv420p, 1080×1920, 29.97 fps, AAC 48 kHz stereo check kiye. 9 audio windows mein source ke against measured peak lag 0 ms aur correlation 0.974–1.000 thi. Har clip ke 4 sampled frames mein dono faces, headroom, caption placement aur changing active words inspect kiye. Individual downloads, byte range playback, hashes, full ZIP aur single selected MP4 plus UTF-8 metadata ZIP pass hue.

## Performance

Same authorized 179.8 s source, existing download, isolated stores, one 720p vertical export, Balanced encoding. Phase 3 comparison mein local heuristics use kiye. Output duration selection ke saath change hoti hai. Single observations ko guaranteed speedup mat samjho.

| Build | Mode | Run time | ASR time | Clip length |
|---|---|---:|---:|---:|
| Phase 2 | CUDA + NVENC | 27.6 s | 16.5 s | 36.84 s |
| Phase 2 | CPU int8 + x264 | 63.7 s | 44.1 s | 36.87 s |
| Phase 3 early test | CUDA + NVENC | 29.6 s | 17.8 s | 39.97 s |
| Phase 3 early test | CPU int8 + x264 | 68.9 s | 48.2 s | 40.01 s |
| Phase 3 final build | CUDA + NVENC | 21.5 s | 10.5 s | 39.97 s |
| Phase 3 final build | CPU int8 + x264 | 54.7 s | 39.0 s | 40.01 s |

Timings machine load ke saath badle. In comparison runs mein transcript cache off tha. Qwen ke saath actual three-clip workflow ka time upar diya hai.

Karaoke style change ke test mein original transcript aur saare 7 validated model reviews cache se aaye. 30.63 s ka 720p export 9.6 s mein bana. Ollama unavailable hone par local heuristics ne 11.5 s mein ek MP4 banayi. Ek isolated Python process mein CUDA devices hide kiye. GPU initialization fail hone par Whisper automatically CPU int8 par aaya aur Hindi recording se 93 timed tokens nikle. Laptop ke permanent GPU settings change nahi hue.

## Tests, fixes aur limitations

- 229 backend tests pass hue. Ek OpenTelemetry deprecation warning aayi. OpenCV target warning ke bawajood YuNet detections mile. Ruff, frontend lint, TypeScript aur production build pass hue. Chrome mein 1440×960 aur 390×844 layouts, settings persistence/reset, progress refresh, preview playback, score breakdown, clipboard aur ZIP option check kiye. Browser console errors zero the.
- Pehle run mein speaker switch ke waqt half-face, ek title sirf “Hi,” aur repeated phrases mile. Panel fit, headroom, fallback, zero-duration Whisper token handling aur title selection fix kiye. “It's why” ko pehle question maana gaya tha. Ab question punctuation ka evidence chahiye. Early benchmark timeout repeat kiya. Ek interrupted zoom test naye isolated folder mein rerun hua.
- 719.117 s test file mein same licensed speech chaar baar repeat ki. First test mein same question alag windows mein aaya. Phrase checks add kiye. Ek cut recording ke end se next intro tak ja raha tha. Ab long reset gaps avoid hote hain. Audio variable ordering bug fix karke resume aur full rerun dono kiye. Final Fast test 36.4 s mein 2 ASR chunks, 1,900 timed tokens, 706 candidates aur 3 unique non-overlapping selections tak gaya. Ye long-file analysis test tha. Multi-hour continuous conversation ki QA baaki hai.
- 4 s controlled mute par 3.47 s trim hua. Cut ke pehle aur baad waveform alignment lag lagbhag 1 ms tha. Controlled zoom cue actual word timestamp par 6.17 s tha. Noise reduction aur quote ke saath render 20.85 s, lag −25 ms tha. Natural reaction recognition is fixture se prove nahi hoti. Corrupt input, retry after valid file replacement, preview, x264 aur temp cleanup bhi pass hue.
- [Google FLEURS Hindi](https://huggingface.co/datasets/google/fleurs) CC BY 4.0, Google, sample IDs 1766, 1784 aur 1718 se bani speech aur Hindi/English joined sample use kiye. Waveform visuals ke saath real ASR, no-face fallback, native Hindi aur Roman script MP4 inspect kiye. Qwen ne dono transcripts par schema-valid output diya. 7 styles ke 6.48 s QA exports mein Hindi conjuncts aur same page par Latin words verify kiye. Is style test mein reference se do dictionary corrections bhi kiye. Ye test excerpts automatic duration defaults se alag hain.
- English scripted two-speaker address aur single-speaker recording available the. Natural Hindi/Hinglish conversation, Indian English accent range, real podcast, true interview, gaming/HUD, reaction creator aur vlog ka representative end-to-end media nahi tha. In categories ki quality unverified hai. Cloud calls, installed Ollama success, GPU out-of-memory under load, every browser/editor control aur fresh YouTube access bhi is phase mein verify nahi hue.
- Emotion, laughter, reactions, speaker identity, background noise aur context ke signals estimates hain. Qwen text review karta hai. Video frames par dedicated emotion model nahi hai. Hindi ASR ne kuch words aur names galat sune, jaise Greenland. Ek alternate long-window Hindi decode mein repeated words aaye, isliye existing short-window approach retain ki. Roman spelling approximate hai. Translation, character-perfect proper nouns aur lip-sync ki guarantee nahi hai. Titles extractive hain aur kabhi sentence fragments reh sakte hain. Post karne se pehle check karna useful hai.

## Evidence aur code

**%LOCALAPPDATA%\ClipForge-Sumit\samples\phase3** ke andar ye files hain.

- browser\results.png, browser\progress.png, browser\advanced.png, browser\phone.png aur verify-15be8c041a.txt
- verified-clip_001.mp4.jpg se verified-clip_003.mp4.jpg tak actual frames
- speech\exports\natural-hi\natural-hi.mp4 aur speech\exports\natural-mix\natural-mix.mp4
- styles\exports\Styles, edit3\exports\Word-cue\Word-cue.mp4, long4 aur per-test benchmark.json files

Project mein badle hue main files backend/app ke quick.py, main.py, autopilot.py aur pipeline ke moments.py, process.py, transcribe.py, visual_analysis.py, captions.py, reframe.py, render.py hain. Naye modules rank.py, reviewer.py, script_text.py aur timeline.py hain. Frontend mein src/app/page.tsx, src/app/results/[id]/page.tsx, src/components/advanced.tsx, src/components/scout.tsx aur src/lib/scout.ts update hue. Tests backend/tests/test_phase3.py aur scripts ke benchmark_scout.py, check_scout_*, verify_run.py mein hain. scripts/autoclip.py pipeline options aur metadata forward karta hai. scripts/scout_model.py pinned optional install helper hai. Existing Windows launchers use kiye.

## Phase 4 ke liye recommendation

Pehle consented creator examples aur human-reviewed Hindi/Hinglish transcripts se selection, ASR aur crop accuracy measure karo. Phir authorized sources ki explicit allowlist, licensing evidence aur duplicate checks design karo. Discovery aur unattended queues ko separate opt-in milestone rakho. Publishing off rakho. Is build mein Phase 4 start nahi kiya.
