# CLAUDE.md — MyETSI

Burmese AI-powered accessible education platform for blind and visually impaired students.
Source of truth: [implementation.md](implementation.md). If this file and the plan disagree, ask the user.

## Mission
Let a blind Burmese-speaking student speak a question and hear a Burmese answer, independently.
**Build accessibility first. Build intelligence second. Expand educational capabilities third.**

## Stack
- Frontend: React + Vite + TypeScript, Tailwind, React Router, react-i18next, MediaRecorder / Web Audio, WebSocket
- Backend: Python + FastAPI, Pydantic, SQLAlchemy, Alembic, pytest
- Data: SQLAlchemy 2 + Alembic. Development: local SQLite (`backend/data/myetsi.db`, gitignored, migrated on startup). Deployment: Supabase (PostgreSQL + pgvector + Auth + Storage)
- AI: pretrained models only. ASR: freococo/myanmar_asr (local CPU). TTS: freococo/MyanmarTTS (local CPU, CC0). LLM: SEA-LION v4.5 27B via its free OpenAI-compatible API (swappable).
- Hosting (Phase 9): Cloudflare Pages (frontend), Render Free (backend), Supabase Free

## Repo layout
Monorepo, own git repo in this folder (not the home-folder repo).
```
myetsi/
  CLAUDE.md
  implementation.md
  frontend/   # see plan section 3.3
  backend/    # see plan section 3.2
```

## Commands (fill in as Phase 1 creates them)
- Frontend (in `frontend/`): `npm install`, `npm run dev` (http://localhost:5173), `npm run dev:phone` (HTTPS on LAN for Android mic testing), `npm run build`, `npm run typecheck`, `npm run lint`, `npm run format`, `npm test`
- Models (once, in `backend/`): `python -m scripts.download_models` downloads ASR + MyanmarTTS (add `--all` for ASR evaluation variants). Weights go to `backend/models/` (gitignored).
- Textbooks (in `backend/`): `python -m scripts.textbooks add <file> --grade 12 --subject biology --title "..." [--page-offset N]`, `... list`, `... delete <id>`, `... reembed`. Files go in `backend/content/` (gitignored except `sample/`). The running server picks up changes within 30 s.
- Retrieval evaluation: `python -m scripts.evaluate_retrieval eval_retrieval/sample_questions.csv` (CSV: subject, question, page; empty page = textbook does not cover it).
- Migrations: `alembic upgrade head` (also run automatically at startup); new model change: `alembic revision --autogenerate -m "..."`.
- TTS evaluation: `python -m scripts.evaluate_tts` writes WAVs + `tts_report.md` to `backend/eval_results/tts/` for listening.
- Manual test guide for Phases 3-5: [docs/TESTING.md](docs/TESTING.md).
- ASR evaluation: put consented clips + `manifest.csv` in `backend/eval_data/` (see its README), then `python -m scripts.evaluate_asr`. The report goes to `backend/eval_results/asr_report.md`.
- LLM evaluation (in `backend/`): put candidate API keys in `.env` (`SEALION_API_KEY`, ...), enable candidates in `eval_llm/candidates.json`, then `python -m scripts.evaluate_llm`. The report goes to `backend/eval_results/llm_report.md` (+ raw `.json`) for native-speaker rating.
- Windows console: set `PYTHONUTF8=1` when printing Burmese text from Python, otherwise cp1252 raises `UnicodeEncodeError`.
- Run backend and frontend together for development: Vite proxies `/api` to `http://localhost:8000`, so frontend code uses relative `/api/...` URLs.
- Backend (in `backend/`): `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements-dev.txt` (runtime deps only: `requirements.txt`), `uvicorn app.main:app --reload`, `pytest`, `ruff check .`, `ruff format .`
- Windows host: PowerShell is primary; use `;` not `&&` there.

## Workflow rules (from plan section 9)
1. Implement **one phase at a time**. Never skip acceptance criteria. Do not start the next phase until the current one is tested and the user approves.
2. Before implementing a phase, explain its tasks, dependencies, expected files and acceptance criteria, and wait for approval.
3. **Ask before making decisions** (libraries, models, schema, structure). Give a recommendation and the reason.
4. Small tasks, always a working app. Never generate the whole project at once.
5. Include error handling and tests with each task.
6. Update docs when an implementation decision changes.
7. Only commit when the user asks.

## Technical rules
- **Free/open-source first.** Do not introduce paid APIs without presenting alternatives and getting approval.
- **No model training** at this stage. Pretrained models only.
- **Modular AI services**: `SpeechToTextService`, `TextToSpeechService`, `AITutorService`, `TextbookRetrievalService`. Callers depend on the interface, never a specific model, so models are swappable.
- **Do not invent model capabilities.** Do not assume streaming, speed, or Burmese quality without verifying or benchmarking. Start with push-to-talk and recorded-audio transcription.
- Design for **CPU and memory limits** (free tier). Prefer small models.
- UUID primary keys, foreign keys, indexes, Row Level Security on student data.
- Never expose private API keys in frontend code. Secrets live in `.env` only; keep `.env.example` current.

## Accessibility (non-negotiable, applies to every phase)
- Semantic HTML first; ARIA only where needed; every control has an accessible name.
- Full keyboard operation, visible focus, large touch targets, no mouse-only interaction.
- Status changes (recording, processing, playing, errors) are announced via live regions.
- Test every feature from a blind student's perspective (keyboard + screen reader), not just visually.
- Works on Android and desktop browsers; microphone permission requested only when needed, with clear denial/unsupported handling.

## Language
- UI strings and screen-reader announcements are **Burmese**, via react-i18next from day one. English kept as a dev/test locale. No hard-coded user-facing strings in components.
- Burmese text is Myanmar Unicode. Never use Zawgyi. Normalize text where needed.
- Verify NVDA / TalkBack Burmese behavior in Phase 8.

## Privacy
- Do not store raw voice recordings by default; process audio temporarily and discard it.
- Treat student data as sensitive. Validate all input, add rate limiting, enforce authorization.
- Do not sacrifice privacy, accessibility, or educational accuracy to save cost.

## AI tutor honesty
- Never claim to have consulted a textbook when no source was retrieved.
- Say when an answer is not verified against a textbook; admit when it does not know.
- Cite textbook title, chapter and page when retrieved from RAG. Never invent references.

## Code style
- TypeScript strict mode. oxlint (with jsx-a11y) + Prettier (no semicolons, single quotes, width 100).
- Python: type hints, Pydantic schemas at API boundaries, ruff for lint and format, pytest tests under `backend/tests/`.
- Keep the structure from plan sections 3.2 / 3.3; keep architecture consistent as it grows.

## Decisions log
- Monorepo, own git repo in `myetsi/`.
- UI in Burmese via react-i18next from day one; English as dev/test locale.
- Tooling: npm, pip + venv, ruff, pytest, Prettier; Vitest + React Testing Library.
- Linter: **oxlint** with the `jsx-a11y` plugin (replaced the earlier ESLint choice because the Vite template ships oxlint). Rules in `frontend/.oxlintrc.json`; a11y violations are errors.
- Frontend versions: React 19, Vite 8, TypeScript 7 (strict), Tailwind v4 (`@tailwindcss/vite`), React Router 7 (library mode), i18next + react-i18next.
- Burmese font: self-hosted Noto Sans Myanmar via `@fontsource` (no Google CDN). Myanmar text uses `line-height: 1.8`.
- i18n: locales in `frontend/src/i18n/locales/{my,en}.json`; default and fallback `my`; `<html lang>` follows the active language. **Burmese strings need native-speaker review.**
- Audio upload limit: 60 s / 10 MB; accepted: webm, ogg, mp4/m4a, wav. Size and type enforced server-side in Phase 1. Duration is enforced client-side (auto-stop at 60 s) until Phase 2 adds audio decoding.
- Audio is uploaded as a **raw request body** (`Content-Type: audio/webm` etc.), not multipart, so it stays in memory and is never spooled to disk. The size cap is enforced while streaming. Declared type must match the file's magic bytes. Errors return `{"detail": {"code", "message"}}`; the frontend maps `code` to a Burmese message.
- Home "audio introduction": plain Burmese text read by the student's own screen reader. Nothing auto-plays. Phase 4 adds a "Listen" button with pre-generated MyanmarTTS audio. (Browser speechSynthesis rejected: Burmese voices are rarely installed.)
- Routes: `/` Home, `/learn` voice session, `*` not found. Pages live in `frontend/src/pages/<Name>/<Name>Page.tsx`.
- Recording start/stop gives Web Audio earcons plus live-region announcements.
- Record control: **one toggle button** (Record ↔ Stop). Focus never moves. State is shown on screen and announced. Play/Replay/Send appear in a `<fieldset>` after recording.
- Keyboard shortcuts on the Learning page (Phase 5): **Alt+Shift+R** record/stop, **Alt+Shift+P** pause/resume the spoken answer, **Alt+Shift+A** answer from the start, **Alt+Shift+L** latest answer, **Escape** stops recording, then the answer audio, then a pending question. (Standalone `VoiceControls` review mode keeps P/A/S for its own recording playback and Send.) Alt+Shift chosen because single-letter keys clash with NVDA/TalkBack quick navigation (WCAG 2.1.4). Shortcuts match `event.code` so they work with a Myanmar keyboard layout, and buttons expose `aria-keyshortcuts`. Defined in `frontend/src/accessibility/keyboard.ts`.
- A "10 seconds left" announcement plays during recording; the on-screen timer is `aria-hidden`.
- Hooks report events via callbacks (`onStart`, `onStop`, `onError`, ...) instead of components watching state in effects (oxlint `react/set-state-in-effect`).
- **Phase 2 ASR:** engine `freococo/myanmar_asr` (Conformer-CTC, 24M params, Apache-2.0), weights pinned to commit `e40d48e354f6ee1b8e15e4fc513cfba7d624e80a`. Model code is **vendored and reviewed** in `backend/app/services/asr/freococo_model.py`; no remote code runs. The openslr80 fine-tune and Whisper are evaluation-only candidates; switch engines only if they win on real student-style clips.
- Verified model facts: 16 kHz mono log-mel + CMVN, greedy CTC, whole-utterance only (**no streaming**), vocab = 2,564 Burmese syllables only (**cannot output English words**), returns nothing for < 0.5 s.
- Audio decoding: **PyAV** (bundled FFmpeg libs), in memory, demuxer forced to the sniffed format. No system ffmpeg, no temp files. PyTorch is the **CPU-only** build (`--extra-index-url .../whl/cpu`).
- Preprocessing: server-side 60 s limit (+2 s grace), silence detection (-45 dBFS, 30 ms frames) → `no_speech`, minimum 0.3 s voiced → `too_short`, edges trimmed with 0.25 s padding, peak-normalized to 0.9 (configurable; compare on/off in evaluation).
- Architecture: `SpeechRecognizer` (engine interface, `recognize(samples) -> syllables`) → `SpeechToTextService` (decode, preprocess, join, timing; bounded concurrency) → `POST /api/speech/transcribe`. The model loads once at startup; if loading fails, the API still runs and transcribe returns 503 `asr_unavailable`.
- Transcript format: `text` = syllables joined without spaces (NFC); `syllables` = raw tokens. Transcripts are student data and are **never logged**.
- Phone testing: Vite dev HTTPS with `@vitejs/plugin-basic-ssl` (mic needs a secure context).
- Pace: build one task at a time, run its tests, and wait for the user's OK before the next.
- Phase 1 scope: no database, auth, WebSocket or AI models.
- **Phase 3 decisions (user, 2026-11-19):** candidates SEA-LION, Gemma 3, Qwen3; conversation history kept in the browser (server stateless, last turns sent per request); curriculum Grade 12 only, six subjects (Myanmar, English, Mathematics, Physics, Chemistry, Biology) in `backend/app/core/curriculum.py`; free-tier hosting and free hosted LLM APIs. Priorities: Burmese accuracy, textbook-grounded answers, privacy, zero cost.
- LLM architecture: `LanguageModel` interface (`app/services/llm/base.py`) with one `OpenAICompatibleModel` adapter (httpx, no vendor SDK) covering SEA-LION, OpenRouter, Groq and local Ollama. Errors map to codes `llm_unavailable`, `llm_timeout`, `llm_rate_limited`, `llm_bad_response`. `<think>` blocks are stripped; output is NFC. Prompts and answers are **never logged**.
- Tutor system prompt (`app/services/tutor_prompts.py`, versioned): English instructions, Burmese answers, 3-6 spoken-style sentences, no Markdown/LaTeX/visual references, admits uncertainty, never claims textbook access. The evaluation uses the same prompt.
- Verified provider facts (2026-11-19): SEA-LION free API is OpenAI-compatible at `https://api.sea-lion.ai/v1`, 10 requests/min/user, one trial key per user, model `aisingapore/Qwen-SEA-LION-v4.5-27B-IT`; its Terms allow using inputs/outputs to improve services. Gemma 3 is not on the Gemini API, the OpenRouter `gemma-3-27b-it:free` page is gone, and the Gemini free tier uses prompts for training with human review. Groq lists no free Qwen3 (only paid preview `qwen/qwen3.8-27b`). **No free hosted option found keeps prompts private**, so only send question text, grade and subject: never names or other identifiers.
- `AITutorService` (`app/services/ai_tutor.py`): `generate_answer(question, grade, subject, conversation_history)` -> `TutorAnswer(answer, model, latency_ms, truncated, grounded=False, prompt_version)`. Validates grade/subject/question (`TutorInputError` codes `empty_question`, `question_too_long`, `unsupported_grade`, `unsupported_subject`). Browser-sent history is untrusted: only user/assistant roles, each message capped, last 8 messages / 6000 chars, oldest dropped first, always starts with a student turn. Leftover Markdown is stripped for listening; a cut-off answer is trimmed to its last full sentence (`။`). Loaded at startup; without `LLM_API_KEY` the app still runs and the tutor is disabled.
- **SEA-LION v4.5 "thinks" (English reasoning) by default**, which used most of the token budget and left empty answers. Disabled via `LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}` (the default): answers in ~7 s instead. Verified live 2026-11-19: Burmese answer, follow-up context kept, refused to invent textbook page content.
- **`POST /api/ai/ask`** (`app/api/conversation.py`): body `{question, grade, subject, conversation_id?, history[]}` -> `{answer, status, conversation_id, grounded, sources[], truncated, model, latency_ms, prompt_version}`. Stateless: `conversation_id` is created by the browser and only echoed. `sources` stays `[]` and `grounded` false until Phase 6. Schema caps: history ≤ 20 items, each message ≤ 4000 chars, roles only user/assistant.
- Error codes (`app/schemas/errors.py`, shared by all endpoints): 422 `invalid_request` (Pydantic; input never echoed) / `empty_question` / `question_too_long` / `unsupported_grade` / `unsupported_subject`; 429 `rate_limited` (this student) / `llm_rate_limited` (app-wide or provider busy), both with `Retry-After`; 502 `llm_bad_response` / `llm_failed`; 503 `llm_unavailable`; 504 `llm_timeout`; 500 `llm_failed`.
- Rate limits (`app/core/rate_limit.py`, in-memory sliding window, per process): 5 questions/min per client IP, 10/min app-wide (= SEA-LION free limit), so students get a clear busy message before the provider refuses. Phase 9: run uvicorn with `--proxy-headers` so the client IP is the student's, not Render's proxy.
- `GET /api/ai/curriculum`: grades and subjects (id, English, Burmese names) for the frontend picker.
- Live check 2026-11-19: quadratic question answered correctly (x = 2 or 3) step by step in Burmese. SEA-LION latency varies a lot (about 7-23 s for a new question; repeats come back in ~1 s, the provider caches identical requests). The frontend must show and announce a clear "thinking" state.
- **Learning page (Task 4):** sections Subject → Voice controls → Ask by typing → Conversation → Shortcuts. Grade shown as text (only 12); subject is a native `<select>` (most reliable with screen readers), remembered in `localStorage` (`myetsi.subject`). After transcription, `VoiceControls` calls `onTranscript` and announces "You said: … Asking the tutor…" as one message (two quick live-region updates cut each other off).
- Typed questions (`components/Tutor/QuestionForm.tsx`): needed because the ASR cannot output English words. Enter sends, Shift+Enter = new line, Enter ignored during IME composition (Burmese keyboards). Text is kept on failure. Busy buttons use `aria-disabled` + `aria-busy`, never `disabled`, so focus is not lost.
- Conversation (`hooks/useTutorConversation.ts`): stored in **`sessionStorage`** (`myetsi.conversation.v1`): survives reload, gone when the tab closes (shared computers). Only completed question/answer pairs are stored; the last 8 messages are sent as history. One question at a time (a second one gets a "still waiting" message). "New conversation" cancels a pending request (AbortController) and clears storage. "Still thinking" is announced after 15 s.
- Announcements: the answer itself is spoken ("AI tutor's answer: …") while the screen shows a short status. The conversation list is **not** a live region (it would re-read history). Every ungrounded answer shows "not checked against a textbook" (honesty rule); cut-off answers say so. **Alt+Shift+L** moves focus to the latest answer (`tabIndex=-1`).
- `askTutor` (`services/api.ts`): JSON POST, 90 s timeout, cancellable (`aborted` code is never shown), reads `Retry-After` into `ApiError.retryAfterSeconds`, rejects replies without an `answer`. Tutor errors map to `tutor.errors.*`; rate-limit messages include the wait time when known.
- **Phase 4 TTS (decided 2026-11-19):** engine `freococo/MyanmarTTS` (StableTTS DiT + flow matching, 31.6M params + Vocos 14.2M; weights CC0, code/vocoder MIT), pinned to `462c8b95b7dc50fb4d1cbf18c49642e247c75ec8`. Inference code **vendored and reviewed** in `app/services/tts/myanmartts_model.py` (PyPI `myanmartts` rejected: pins numpy<2.3, pulls training deps); torchdiffeq replaced by a fixed-step Euler loop. Weights load strictly (safetensors fp16 -> float32; `vocos.pt` with `weights_only=True`). Voice = model's CC0 reference clip `samples/sample_0.wav`. Fixed seed so the same sentence sounds the same.
- TTS settings: 8 Euler steps (`TTS_STEPS`; 12 = model default), cfg 3.0, peak-normalized to 0.9 (raw output exceeds 1.0), output **WAV 16-bit 22.05 kHz mono** (plays everywhere, half of native 44.1 kHz). Measured on the dev laptop: ~5-10 s CPU per 5-8 s sentence (noisy), so answers are **split into segments** (sentence ends, then `၊`/commas, then spaces; max 120 chars, tiny pieces merged) and streamed.
- Speech text preparation (`app/utils/speech_text.py`): the model only knows Myanmar script, digits and basic punctuation. Bracketed English is removed, Latin tokens ≤3 letters or ALL-CAPS ≤5 are spelled with Burmese letter names (DNA -> ဒီအန်အေ; **needs native review**), longer English words are dropped, maths symbols become words (+ = အပေါင်း, = = ညီမျှ, ...). The tutor prompt (v2026-11-19.2) asks for technical terms in Burmese script.
- `POST /api/speech/synthesize` `{text, language: "my"}` -> `audio/wav` bytes (headers `X-Audio-Duration`, `X-Processing-Ms`, `X-TTS-Engine`), max 600 chars, 60/min per client; codes `empty_text`, `text_too_long`, `nothing_to_say`, `tts_unavailable`, `synthesis_failed`. `/api/ai/ask` also returns `speech_segments`.
- **Phase 5 WebSocket `/ws/learning-session`** (`app/api/session.py`, protocol documented there): `start` (grade, subject, speak, history) -> `ready`; `ask_text` / `ask_audio` + one binary frame, each with a **client-chosen `turn`**; server streams `status` (transcribing/thinking/speaking), `transcript`, `answer`, `audio` + binary WAV per segment, `audio_error`, `done`, `error`. A new question **interrupts** the running turn (task cancelled); `cancel`, `reset`, `set_subject`, `set_speak`, `ping`. History lives per connection; the browser re-sends it on reconnect (session recovery). **Origin is checked** (WebSockets bypass CORS): other origins get 403. Shares the tutor rate limit with REST. 10 min idle timeout. Vite proxies `/ws` with `ws: true`.
- Frontend Phase 5: `services/learningSession.ts` (reconnect back-off 1/2/4/8/15 s, 25 s ping, pairs `audio` JSON with the next binary frame), `hooks/useLearningSession.ts`, `hooks/useAnswerAudio.ts` (segment queue on one `Audio` element; waiting/playing/paused/stopped/ended; silent-WAV unlock inside the click for mobile autoplay), `services/conversationStore.ts` (sessionStorage). The REST `useTutorConversation` hook was removed (`askTutor` REST client kept).
- **Hands-free voice:** on the Learning page recording is sent as soon as it stops (no Play/Send review) and **stops automatically after 2 s of silence once speech was heard** (Web Audio level > -45 dBFS; never before 1 s; off without Web Audio). Starting a recording stops the answer audio and cancels a pending question.
- Announcements with spoken answers: "Answer received. Playing it now." only (the screen reader must not read the full text over the MyanmarTTS voice); full text is announced only when there is no audio. Pause/Stop are announced only when the student pressed them. A "Speak answers aloud (MyanmarTTS)" checkbox (localStorage `myetsi.speakAnswers`) turns synthesis off server-side (`set_speak`). A dropped connection during a question gives one combined message.
- Live check 2026-11-19 (real ASR + SEA-LION + MyanmarTTS over the WebSocket): typed question -> answer 8.3 s -> first audio +4 s, 34 s of speech generated in ~17 s (no playback gaps); voice question transcribed in 0.1 s; foreign origin rejected (403).
- **Speech-recognition errors (2026-11-19):** the ASR often mishears syllables. Voice questions are sent to the tutor with `spoken=True` (WebSocket: automatic for `ask_audio`; REST: `"spoken": true`), which appends a section to the system prompt (v2026-11-19.3): recover the most likely intended question from the subject and conversation, **start the answer by restating the question as understood** ("သင်မေးတာက ... ဖြစ်မယ် ထင်ပါတယ်။") so a blind student can tell they were misheard, and if the text is not a sensible question, do not invent a meaning: ask them to say it again or type it. Verified live: missing tone marks, an English term heard as Burmese syllables (ဖိုတိုဆင်သီးဆစ်) and dropped syllables were all recovered; random words got a request to repeat. Next step for accuracy: run `scripts.evaluate_asr` on real clips and compare the openslr80 fine-tune (`download_models --all`).
- **Phase 6 RAG (decided 2026-11-19, all local: no quota, textbook text and questions stay on the server):**
  - Embeddings: `intfloat/multilingual-e5-small` (MIT, 118M, 384-dim), pinned `614241f622f53c4eeff9890bdc4f31cfecc418b3`. Encoder **written in-repo** (`app/services/rag/e5_model.py`, plain BERT) instead of adding `transformers`; verified against transformers' BertModel (max abs diff 2.5e-7). Tokenizer via `tokenizers` (`tokenizer.json`). "query: " / "passage: " prefixes, mean pooling, L2-normalized.
  - Retrieval (`app/services/textbook_retrieval.py`): **hybrid** dense cosine + BM25 over Burmese syllable unigrams/bigrams (`app/services/rag/lexical.py`, question particles dropped), reciprocal-rank fusion, per grade+subject in-memory index, auto-reload when textbooks change (checked every 30 s). Candidate only if cosine >= `RAG_MIN_SIMILARITY` (0.79) or a clear keyword match; top 4. Questions naming a page ("စာမျက်နှာ ၄၅") return that page. Short follow-ups are searched together with the previous question. Measured on e5: correct passages score ~0.83-0.90, off-topic ~0.75-0.78 (small margins, hence hybrid + the SOURCES check).
  - **Grounding is decided by the model, citations by the app:** passages are numbered in the prompt; the model ends with `SOURCES: 1, 3` / `SOURCES: none` (removed from the answer; missing line = not grounded). The app appends the Burmese citation built from database metadata ("ဤအဖြေသည် <title>၊ <chapter>၊ စာမျက်နှာ ၃ နှင့် ၄ ကို အခြေခံထားပါသည်။"), so references can never be invented. If the subject has textbooks but none was used, it appends "not found in the textbook, not verified". Subjects without textbooks get no spoken note (the UI note remains). Prompt v2026-11-19.4 switches the "no textbook" rule for a "only these passages" rule when passages exist. Retrieval errors never fail an answer.
  - Documents (`app/services/document_processing.py`): PDF via **pypdfium2** (Apache/BSD) text layer; scanned pages OCR'd only if `pytesseract` + Tesseract `mya` are installed (optional). UTF-8 .txt/.md with `# Chapter` and `<!-- page N -->`. NFC + whitespace/hyphen cleanup; **Zawgyi detected with Google myanmartools and rejected** (no reliable converter added). Chapters from headings (`အခန်း ၃`, `သင်ခန်းစာ`, `Chapter`, `Unit`, `Lesson`). Chunks: whole sentences, <= 700 chars, never across pages or chapters, 1-sentence overlap. Printed page = PDF page + `--page-offset`. Same file twice is refused (SHA-256).
  - Schema (Alembic `81b69eb93e49`): `grades`, `subjects` (seeded from `app/core/curriculum.py`), `textbooks`, `textbook_chunks` (UUID PKs, FKs, indexes; embedding stored as float32 bytes; becomes pgvector `vector(384)` on Supabase in Phase 9). Ingestion is **CLI only**: an upload API needs admin auth (Phase 7).
  - API: `/api/ai/ask` and the WebSocket `answer` include `sources` [{textbook, chapter, page}] and `grounded`; `/api/ai/curriculum` lists textbook titles per subject. UI shows "based on the textbook" or "not checked against a textbook".
  - `backend/content/sample/` has short Biology/Chemistry notes **written for testing, not official textbooks**. Real textbooks must be legally obtained (plan 6.1).

## Phase status
See the plan, section 5. **Phases 3-6 are implemented.** The MVP voice loop (Phase 5) works end to end, and the tutor now answers from textbooks with real citations (Phase 6). Automated: backend 262 tests, frontend 128 tests, all green. Open (user): add real, legally obtained Grade 12 textbooks and run `scripts.evaluate_retrieval` with their own questions; manual checks in [docs/TESTING.md](docs/TESTING.md); native-speaker review (LLM/TTS reports, Burmese UI strings, citation wording); Phase 2 ASR report; Phase 1 NVDA/Android checks. Next: Phase 7 (student accounts and learning history). Not committed yet (user commits).
MVP target: end of Phase 5 (speak a Burmese question, hear a Burmese answer).
