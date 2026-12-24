# Component research & licensing

Before writing code, the main open-source projects for each part of the pipeline were evaluated for
maintenance, license, hardware needs, Windows/Python 3.14 compatibility and whether they run fully
offline. The guiding rule was: **reuse proven engines, keep the dependency tree small, and avoid
anything that needs an account, a cloud service or PyTorch just to run.**

Verified on the target machine (Windows 11, Ryzen 7 7700, 31 GB RAM, RTX 5060 8 GB / sm_120,
Python 3.14, Node 22, FFmpeg 9.0.2): every selected Python package has native cp314/abi3 wheels.

## Selected

| Component | Role in ClipForge | License | Why |
|---|---|---|---|
| **FFmpeg / FFprobe** (gyan.dev build) | Probing, audio extraction, proxy encode, filter-graph rendering (crop, blur, split, overlay, `ass` captions, `loudnorm`), NVENC/x264 encoding | LGPL/GPL (used as an external program, not linked or redistributed) | The fastest and most capable engine; filter graphs render a clip in seconds and stream from disk. |
| **libass** (inside FFmpeg) | Burned-in animated captions (ASS: per-word highlight, pop, karaoke `\kf`, fade) | ISC | Professional subtitle typesetting without a browser renderer. |
| **faster-whisper 1.2.1** + **CTranslate2 4.9** | Speech recognition with word timestamps, Silero VAD, batched GPU inference | MIT / MIT | 4× faster than openai-whisper at the same accuracy, int8/float16, CPU + CUDA, no PyTorch. Verified working on the RTX 5060 (Blackwell) with float16, int8_float16 and int8. |
| Whisper models (Systran/faster-whisper-*, large-v3-turbo) | Model weights | MIT | Downloaded once from Hugging Face into `data/models`, then fully offline. |
| **nvidia-cublas-cu12** | cuBLAS runtime for CTranslate2 on Windows | NVIDIA runtime EULA (redistributable) | CTranslate2's Windows wheel bundles cuDNN but not cuBLAS. Installed only when an NVIDIA GPU is present. |
| **yt-dlp 2026.10.26** | URL metadata + download (YouTube, Twitch VODs, …) | Unlicense | Actively maintained, handles stream merging. Used **without cookies/logins**; DRM, private and live-in-progress media are refused. |
| **OpenCV 5.1 (headless)** | Frame analysis, face detection runtime | Apache-2.0 | Single wheel, abi3, no GUI deps. |
| **YuNet face detector** (OpenCV Zoo, `face_detection_yunet_2023mar.onnx`, 230 KB) | Face + landmark detection for reframing, active-speaker heuristic, facecam detection | MIT | Accurate, ~ms per frame on CPU, landmarks include mouth corners. Haar cascade (bundled with OpenCV) is the automatic fallback. |
| **FastAPI 0.164 / Uvicorn 0.54 / Starlette 1.10** | Local REST API, HTTP range streaming of video | MIT / BSD-3 / BSD-3 | Async, simple, range requests for `<video>` seeking. |
| **SQLite** (stdlib) | Projects, clips, jobs, exports | Public domain | Zero-config persistence; WAL mode for concurrent workers. |
| **NumPy, psutil, httpx** | Signal processing, hardware info, local HTTP | BSD-3 | Small and standard. |
| **Anthropic Python SDK 2.10** | Optional Claude review of candidate moments | MIT | Only used if the user configures it. |
| **Next.js 16.4 / React 19.3 / Tailwind CSS 4.3** | UI | MIT | Requested stack; client-rendered app served on `localhost:3000`. |
| **lucide-react**, **Geist** font (`geist` npm, bundled files) | Icons, UI font | ISC, OFL-1.1 | Font files ship in the package, so no Google Fonts request at runtime or build time. |

Caption fonts are referenced **by name** (fonts that come with Windows: Arial, Impact, Segoe UI,
Georgia, Verdana, …). No font files are bundled or redistributed.

## Evaluated and not used (and what replaced them)

| Project | License | Decision |
|---|---|---|
| **openai-whisper** | MIT | Requires PyTorch (~2.5 GB) and is several times slower than CTranslate2. faster-whisper uses the same weights. |
| **WhisperX** | BSD-2 | Better word alignment, but needs PyTorch + wav2vec2 models and pyannote (gated, HF token). faster-whisper's word timestamps are sufficient for captions; sentence boundaries are refined from pauses. |
| **pyannote.audio** (speaker diarization) | MIT, models gated | Requires a Hugging Face account/token and PyTorch. Replaced by a **visual active-speaker heuristic** (mouth-region motion per tracked face, with hysteresis). True audio diarization is a documented limitation. |
| **ClipsAI** | MIT | Closest open-source equivalent (transcript clip finder + speaker-based resize). Depends on WhisperX + pyannote + MediaPipe + PyTorch. Its ideas (scene-aware resizing, transcript-based segments) informed the design; the engine here is independent and lighter. |
| **PySceneDetect** | BSD-3 | Its ContentDetector decodes frames in Python, which is slow for 8-hour 1080p streams. ClipForge applies the same frame-difference idea on a 96 px grayscale stream piped from FFmpeg at 2 fps (keyframe-only decoding for streams > 3 h). |
| **MediaPipe** | Apache-2.0 | The legacy `solutions` API is gone in current releases; the Tasks API needs separate model files and adds a large dependency. YuNet via OpenCV covers detection + landmarks. |
| **Auto-Editor** | Unlicense | Excellent silence cutter, but ClipForge only needs silence *measurements* (RMS per 100 ms), which are computed directly from the WAV. |
| **MoviePy** | MIT | Python frame-by-frame compositing is far slower than a single FFmpeg filter graph. |
| **Remotion** | Remotion License (company license required for some organizations) | Needs a headless Chromium render per clip. libass gives animated captions inside FFmpeg at a fraction of the cost, with no license questions. |
| Commercial tools (Opus Clip, Vizard, Captions) | Proprietary | Used only as product inspiration for the workflow. No code, assets or styles were copied. |

## Platform findings that shaped the code

* **RTX 50-series (sm_120):** community reports show CTranslate2 failing with `int8_float16` on some
  Blackwell setups. ClipForge never assumes: it loads the model, runs a real encoder pass, and falls
  back float16 → int8_float16 → int8 → CPU. On this machine all three GPU types worked.
* **PyAV 19 vs faster-whisper 1.2.1:** faster-whisper's own audio decoder passes an argument PyAV 19
  removed. ClipForge decodes audio with FFmpeg into a 16 kHz WAV and feeds NumPy chunks, which is also
  what makes 8-hour files work without loading them into RAM.
* **Edge and AV1/HEVC:** Edge on Windows only plays AV1/HEVC with optional Store extensions, so any
  source that is not H.264 (MP4/MOV) or VP8/VP9 (WebM) gets a 540p H.264 preview proxy for the editor.
  Exports always use the original file.
* **Next.js telemetry** is on by default; the start/setup scripts set `NEXT_TELEMETRY_DISABLED=1`
  and run `next telemetry disable`.

## Respecting platform rules

URL import uses yt-dlp exactly as a viewer would: no cookies, no account, no DRM circumvention
(`allow_unplayable_formats` is off and DRM-only media is refused), playlists and live-in-progress
streams are rejected. Users are responsible for importing only content they own or are authorized
to use.
