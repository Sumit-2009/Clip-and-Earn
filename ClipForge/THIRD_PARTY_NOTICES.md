# Third-party notices · personal x64 build

This private package is for use on the owner's PC. No public release or redistribution rights are asserted. Review all terms and supply applicable corresponding sources before any external distribution.

- ClipForge Studio contributors, MIT. Included in licenses/clipforge.txt. [Project](https://github.com/druvemedia/clipforge).
- Microsoft WebView2 SDK 1.0.3537.50 redistributable controls and loader. See licenses/webview.txt. The [Evergreen runtime](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) is supplied separately by Windows/Microsoft.
- Python Software Foundation terms in python/LICENSE.txt. Installed packages retain license and metadata files under python/Lib/site-packages, including FastAPI, NumPy, OpenCV, CTranslate2, faster-whisper, PyAV, yt-dlp, ONNX Runtime and transitive dependencies.
- [NVIDIA CUDA license and supplement](https://docs.nvidia.com/cuda/eula/index.html) apply to cuBLAS and NVRTC. See NVIDIA distribution license files in Python package metadata. The GPU driver is external. Do not distribute GPU runtime files independently.
- [Gyan FFmpeg essentials](https://www.gyan.dev/ffmpeg/builds/) 9.1 includes FFmpeg and FFprobe as standalone programs under GPLv3. See licenses/ffmpeg.txt and [upstream sources](https://ffmpeg.org/download.html). No public offer of binaries. Keep matching source and build materials before distributing any copy. PyAV includes its own libraries and notices.
- [Node.js](https://nodejs.org/), Next.js, React, Lucide and frontend dependencies. See licenses/node.txt and licenses/web for collected upstream licenses, including development-time notices.
- [Whisper](https://github.com/openai/whisper) and [Systran Small conversion](https://huggingface.co/Systran/faster-whisper-small), MIT. See licenses/whisper.txt. OpenCV Zoo YuNet face detector terms in licenses/yunet.txt.
- [llama.cpp](https://github.com/ggml-org/llama.cpp) CPU server, MIT and bundled OpenMP terms in licenses/llama.txt and llama/LICENSE-LLVM-OpenMP. Optional [Qwen3 1.7B GGUF](https://huggingface.co/unsloth/Qwen3-1.7B-GGUF) under Apache-2.0 is downloaded separately only on request.
- Windows system fonts are used on the local machine. User videos, transcripts, test media, credentials and private configuration are excluded.


## Original source repository notices (development checkout only)

# Third-party notices

ClipForge Studio is MIT-licensed (see [LICENSE](LICENSE)). It builds on the open-source projects
below. Python and npm packages are installed from their registries by `setup.bat`, so they aren't
redistributed in this repository. Their own licenses apply. See [docs/RESEARCH.md](docs/RESEARCH.md)
for why each component was chosen.

## Bundled in this repository

| File | Project | License |
|---|---|---|
| `backend/assets/face_detection_yunet_2023mar.onnx` | YuNet face detector, [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (Shiqi Yu et al.) | MIT ([license file](https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE)) |

## External programs (not bundled)

| Program | Use | License |
|---|---|---|
| [FFmpeg / FFprobe](https://ffmpeg.org/) | Decoding, filtering, encoding (run as a separate process, never linked) | LGPL-2.1+ / GPL depending on the build you install |
| libass (inside FFmpeg) | Burned-in subtitles | ISC |

## Runtime dependencies

| Package | License |
|---|---|
| faster-whisper, CTranslate2 | MIT |
| Whisper model weights (OpenAI, converted by Systran / Mobius Labs), downloaded on first use | MIT |
| OpenCV (`opencv-python-headless`) | Apache-2.0 (the wheels bundle FFmpeg under LGPL) |
| yt-dlp | Unlicense |
| FastAPI, Pydantic | MIT |
| Uvicorn, Starlette, httpx, NumPy, psutil | BSD-3-Clause |
| python-multipart | Apache-2.0 |
| Anthropic Python SDK (optional AI review) | MIT |
| onnxruntime, PyAV (pulled in by faster-whisper) | MIT, BSD-3-Clause |
| nvidia-cublas-cu12 (installed only with an NVIDIA GPU) | NVIDIA Software License (runtime redistribution permitted) |
| Next.js, React, Tailwind CSS | MIT |
| lucide-react | ISC |
| Geist font (`geist` npm package) | SIL Open Font License 1.1 |
| clsx | MIT |

Caption fonts are referenced by name (fonts that ship with Windows) and aren't included.

Product names mentioned in documentation (YouTube, Instagram, TikTok, Opus Clip, …) are trademarks
of their owners. ClipForge Studio isn't affiliated with any of them.
