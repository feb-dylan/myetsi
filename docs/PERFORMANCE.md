# MyETSI performance (Phase 8.4)

Measured 2026-11-20 on the development laptop (12 logical CPUs, 7.7 GB RAM, Windows 11) with
`python -m scripts.benchmark` (details: `backend/eval_results/benchmark.md`) and the live
tutor run of `scripts.evaluate_burmese`. Re-run both after any model or setting change.

## Where the time goes (one question)

| Stage | All CPUs | 2 CPU threads (small server) |
|---|---|---|
| Recording upload | depends on the network (a 5 s WebM/Opus question is roughly 20-80 KB) | |
| Speech recognition | 0.1 s (RTF 0.02) | 0.1 s |
| Textbook search | < 0.05 s | < 0.05 s |
| Language model (SEA-LION, network) | median about 7.5 s; long questions about 28 s; 1 of 20 timed out at 60 s | same |
| First spoken sentence (MyanmarTTS) | 4.0 s | 4.6 s |
| Whole spoken answer (MyanmarTTS) | 10 s for 22 s of speech (RTF 0.46) | 11 s (RTF 0.51) |
| **Question to first sound** | **about 12 s typical** (ASR + LLM + first sentence) | about 12.5 s |

- The language model is by far the slowest part and is outside our control (free shared API).
- Speech synthesis runs about twice as fast as real time even on 2 threads, so after the first
  sentence the answer plays without gaps.
- Every learning-session turn now reports its own timings (`done.timings` on the WebSocket and
  one log line per question with numbers only): `asr_ms`, `tutor_ms`, `answer_ms`,
  `first_audio_ms`, `tts_ms`, `total_ms`, `audio_bytes`. Use them on the deployed server.

## Memory

| Server process | Before Phase 8 | After |
|---|---|---|
| Python + PyTorch + app | 258 MB | 257 MB |
| + speech recognition | +98 MB | +99 MB |
| + MyanmarTTS | +361 MB | +222 MB |
| + embeddings (e5) + textbook index | +610 MB | +251 MB |
| **Peak while answering** | **1,337 MB** | **1,055 MB** |

Change (Phase 8): the e5 encoder and MyanmarTTS are built without random weights and take the
loaded weights as they are (`load_state_dict(assign=True)`), so there is no second copy. e5's
250k-token word table is now read from the memory-mapped file only where needed. Outputs are
**bit-identical** (embeddings and TTS audio compared before/after: max difference 0).

### What this means for hosting (decided 2026-11-20, done in Phase 9)

About 1.1 GB is needed with all three local models, so **Render Free (512 MB) is not enough**.
Options to compare in Phase 9 (check current limits and prices then):

1. A free host with more memory, e.g. a Hugging Face Space (CPU) or an Oracle Cloud Always Free VM.
2. A paid plan with at least 2 GB RAM.
3. Keep the backend small and turn features off there (`TTS_ENGINE=none`, the student's own
   screen reader reads answers; or `EMBEDDING_ENGINE=none`, keyword-only textbook search).
   Each saves about 220-250 MB, but costs voice or retrieval quality.

**Decision:** try free hosts first (1). If none can hold it, run the backend on localhost with
the best settings this laptop allows. The laptop has no strong CPU or GPU, so the local
setup must not depend on computer power: CPU only, a few threads, light settings, and no
heavy benchmark runs.

**Result (Phase 9):** no free host fits (Hugging Face Docker/Gradio Spaces now need PRO), so
MyETSI runs on the laptop with `python -m scripts.serve` (2 threads, one process) behind a free
Cloudflare quick tunnel: see [DEPLOYMENT.md](DEPLOYMENT.md). Measured there through the tunnel:
peak 877 MB while answering, about 400 MB idle, 0.5% of one core when idle, first sound 12.4 s,
38.5 s of speech generated in 23-29 s.

## Frontend

- Production bundle: 417 KB JavaScript (125 KB gzipped) + 18 KB CSS + Noto Sans Myanmar
  (47 KB per weight, woff2). Fine on a slow mobile connection after the first load.
- Code splitting was considered and **not** done: lazily loaded pages render their heading
  later, which breaks moving focus to the new page's heading for screen-reader users. The
  saving (about 20-30 KB gzipped) is not worth that.

## Not measured here

- Many students at once: one CPU-heavy synthesis at a time (`MAX_CONCURRENT_SYNTHESES=1`) and
  the SEA-LION limit of 10 questions per minute for the whole app are the real ceilings. Measure
  on the deployed server in Phase 9.
- Mobile data use and battery: check during user testing (docs/USER_TESTING.md).
