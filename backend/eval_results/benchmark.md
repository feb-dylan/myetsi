# MyETSI performance benchmark (Phase 8.4)

- Date: 2026-11-20 15:21
- Machine: Intel64 Family 6 Model 154 Stepping 4, GenuineIntel, 12 logical CPUs, 7878 MB RAM, Windows 11
- CPU threads for ASR/TTS: 2; TTS steps: 8
- Questions: 6 (MyanmarTTS-generated questions)
- Language model: not called (use --llm)

## Time per stage

RTF = processing time / audio length (below 1 = faster than real time). Cores = average CPU cores busy during the stage.

| Stage | Median | 90th percentile | RTF | Cores |
|---|---|---|---|---|
| Speech recognition (per question) | 0.08 s | 0.09 s | 0.01 | - |
| Textbook search | 0.00 s | 0.03 s | - | - |
| First spoken sentence (TTS) | 4.58 s | 4.80 s | - | 1.9 |
| Whole spoken answer (TTS) | 11.25 s | 11.35 s | 0.51 | - |
| **Question to first audio** (ASR + search + LLM + first TTS) | 4.67 s | 4.91 s | - | - |
| Question to last audio | 11.33 s | 11.44 s | - | - |

Without `--llm`, add the language model time (typically 7-25 s with SEA-LION) to the first-audio time.

## Model loading

| Model | Load time |
|---|---|
| speech recognition (ASR) | 0.5 s |
| speech synthesis (TTS) | 1.7 s |
| embeddings + textbook index | 0.6 s |

## Memory (resident set size of the server process)

| After | Memory |
|---|---|
| Python + app code | 258 MB |
| + speech recognition (ASR) | 355 MB |
| + speech synthesis (TTS) | 574 MB |
| + embeddings + textbook index | 824 MB |
| **Peak while answering** | **1055 MB** |

Render Free has 512 MB: **does not fit** (keeping about 60 MB headroom). See docs/PERFORMANCE.md for options.
