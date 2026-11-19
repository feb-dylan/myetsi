# CLAUDE.md — MyETSI

Burmese AI-powered accessible education platform for blind and visually impaired students.
Source of truth: [implementation.md](implementation.md). If this file and the plan disagree, ask the user.

## Mission
Let a blind Burmese-speaking student speak a question and hear a Burmese answer, independently.
**Build accessibility first. Build intelligence second. Expand educational capabilities third.**

## Stack
- Frontend: React + Vite + TypeScript, Tailwind, React Router, react-i18next, MediaRecorder / Web Audio, WebSocket
- Backend: Python + FastAPI, Pydantic, SQLAlchemy, Alembic, pytest
- Data: Supabase (PostgreSQL + pgvector + Auth + Storage)
- AI: pretrained open-source models only (ASR: freococo Myanmar ASR / Whisper; TTS: MyanmarTTS; LLM: Qwen / Llama / Gemma, to be evaluated)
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
- ASR model (once, in `backend/`): `python -m scripts.download_models` (add `--all` for evaluation variants). Weights go to `backend/models/` (gitignored).
- ASR evaluation: put consented clips + `manifest.csv` in `backend/eval_data/` (see its README), then `python -m scripts.evaluate_asr`. The report goes to `backend/eval_results/asr_report.md`.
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
- Keyboard shortcuts on the Learning page: **Alt+Shift+R** record/stop, **Alt+Shift+P** play/pause, **Alt+Shift+A** play from start, **Alt+Shift+S** send, **Escape** stop recording or playback. Chosen because single-letter keys clash with NVDA/TalkBack quick navigation (WCAG 2.1.4). Shortcuts match `event.code` so they work with a Myanmar keyboard layout, and buttons expose `aria-keyshortcuts`. Defined in `frontend/src/accessibility/keyboard.ts`.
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

## Phase status
See the plan, section 5. Current phase: **Phase 2 implemented (Burmese ASR). Automated checks pass, including real-model tests. Waiting on the user's real-speaker evaluation clips to produce the recognition report, which is the last Phase 2 deliverable.** Phase 1 was committed by the user; its manual NVDA/Android checks are still to be reported.
MVP target: end of Phase 5 (speak a Burmese question, hear a Burmese answer).
