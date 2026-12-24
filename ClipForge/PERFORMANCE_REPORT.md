# ClipScout AI performance on Sumit's laptop

## Comparable runs from the Phase 5 desktop QA logs

All four runs used the same 179.774 second speech recording, one 720 × 1280 clip and local highlight rules. Timing includes local processing. These figures exclude a fresh network download. The visual worker overlaps speech analysis, so adding stage times double-counts work.

| Run | Elapsed | Whisper | Visual worker | Encode and probe | Encoder |
| --- | ---: | ---: | ---: | ---: | --- |
| Earlier baseline | 25.31 s | 11.9 s | No separate measurement | No separate measurement | GPU baseline |
| Desktop Balanced | 19.88 s | 7.8 s | 9.6 s | 2.80 s | NVENC |
| Change style with cached transcript | 9.73 s | 0.0 s | Cached | 2.76 s | NVENC |
| Eco CPU | 43.22 s | 24.9 s | 5.5 s | 11.77 s | libx264 |

The Balanced observation was 5.43 s faster than the earlier baseline. Each row is a single observation. CPU Eco changes the sampling profile too. These results do not isolate the speed of individual hardware components or predict a long video’s runtime.

| Desktop sample | Peak summed process memory | System GPU memory at peak | Peak GPU use | Peak observed temp data |
| --- | ---: | ---: | ---: | ---: |
| Balanced | 1,896 MiB | 728 MiB | 76% | 6 MiB |
| Restyle | 1,892 MiB | 574 MiB | 27% | 8 MiB |
| Eco CPU | 2,412 MiB | 443 MiB | 0% | 5 MiB |

Process totals can include shared memory. GPU counters cover the whole laptop, including the display. Short peaks may fall between samples. QA service startup recorded 2.359 s on a warm launch. The approved queue ran a separate 222.254 s source in 39.28 s and delivered three clips using local media.

Evidence under `%LOCALAPPDATA%\ClipForge-Sumit` includes `samples\phase3\phase5-before\benchmark.json`, `Phase5-bench\{balanced,restyle,cpu}.json`, and `QA Desktop टेस्ट\{agent2.log,fallback.log,desktop-service.json}`. The CPU fallback log records CUDA being unavailable to that test process. A physical GPU fault was not induced.

## Recovery and audio alignment tests on 24 December 2026

The interrupted source was already on disk. The first isolated retry began at 13:07:58 and reported success at 13:09:25, approximately 87 seconds including cold model loading. The old summary counted the overnight interruption as processing time and reported 100,462.8 s. The patch times a resume from the start of that attempt and retains the original creation time. Quality mode, cold loading and concurrent tests make this run unsuitable for comparison with the table above.

A separate controlled edit started 20 s into the same speech recording and used a 56 s interval at 29.97 fps. Ten fixed 50-frame cuts produced 11 retained spans. The test aligned two-second speech samples by waveform correlation at 8 kHz. The original block-based audio selection reached 6.625 ms of measured displacement. After the change the largest measured displacement was one sample, 0.125 ms, including with loudness normalization. Silence in the very first source interval had no usable waveform, so the comparison used the same speech interval for both versions. These forced edits test timing, not the choice of pauses.

Run `scripts/check_cut_sync.py` with the project Python and the local desktop QA fixture for the normalized check. It also checks that delayed audio and a truncated file fail quality control. The deliberately damaged files are test inputs in a separate temporary QA directory.

**Suggested defaults** Keep Balanced, automatic device selection and Whisper Small. Use Eco CPU on battery or when GPU resources are needed elsewhere. Keep one main analysis and one export worker. Prefer cached restyling for caption changes. Review log timings on the actual source before choosing Quality for a long job.
