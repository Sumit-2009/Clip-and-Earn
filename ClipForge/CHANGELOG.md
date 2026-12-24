# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **Vertical-first output.** 9:16 at 1080×1920 is the default everywhere (preview, editor, export).
- **Export presets:** Instagram Reels, YouTube Shorts, TikTok (1080×1920), Square Social
  (1080×1080), YouTube Landscape (1920×1080), and Custom. Every file is probed after rendering and
  the export fails if its size doesn't match.
- **Six layouts:** full-screen vertical, speaker tracking, gameplay + facecam overlay,
  gameplay + facecam split, blurred background, manual crop.
- **Gaming:** gameplay-first split (the whole game frame, no crop) with blurred fill, removal of
  the stream's built-in cam from the gameplay picture (`delogo`), and safe-zone placement of the
  overlay cam.
- **Captions:** safe-area clamping for Reels/Shorts/TikTok UI zones, safe-width line limits, larger
  default sizes, and sizes based on the frame's short side.
- Editor **Safe zones** overlay and platform-labelled aspect selector.
- **Automatic 9:16 previews** for every clip, rendered in a dedicated background lane, with stale
  detection after edits.
- Constant frame rate output that keeps standard source rates (capped at 60 fps).
- **Autopilot**: paste a link or path and get finished, quality-checked clips, including clipping
  live streams while they're running.
- Open-source project files: LICENSE (MIT), CONTRIBUTING, CODE_OF_CONDUCT, SECURITY,
  THIRD_PARTY_NOTICES, issue/PR templates, CI.
- Backend test suite (158 tests, including real FFmpeg renders of every layout), Ruff config, and a
  clean ESLint baseline.

### Fixed
- Audio without real pauses (constant game sound or music) had normal speech classified as
  silence, which hid loud reactions. The silence threshold now stays at least 10 dB below the
  typical speech level.
- Captions on 16:9 and 1:1 exports were scaled by width and came out about 1.8× too large.
- Job "elapsed" time didn't update while a job was running.
- The editor timeline could request its waveform in a loop for clips starting near 0:00.

## [1.0.0]

### Added
- Local AI clipping studio: YouTube/VOD, file and livestream import; chunked faster-whisper
  transcription; moment detection with ten scoring dimensions; face-tracked reframing; animated
  captions; editor; NVENC/x264 export; project management; job queue; optional Ollama, Claude or
  OpenAI-compatible review.
