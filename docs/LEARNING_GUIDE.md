# Learn MyETSI like an engineer — step-by-step study plan

You built MyETSI with an AI agent. This guide teaches you the whole system,
**one session at a time**: high-level idea first, then the exact files, then you
test the feature yourself, then 3 questions to check you can explain it back.
Say *"next session"* when you're ready to continue. Keep `CLAUDE.md` open beside
this file — it is the project's decision log and the fastest truth source.

> **Freeze rule (2026-12-13, user): learning phase is read-only.** No code
> changes during study unless the user explicitly asks for a change, or a
> critical bug would break the project show. Explanations and tests only.

**How each session works**

1. **Story** — the idea in plain words: what happens, in order, no code.
2. **Tech used** — which technology does each step (model/API/browser feature names only).
3. **Trace** — follow one request/feature through the story, step by step.
4. **Test yourself** — run the app, do the thing, observe it. No code reading required.
5. **Explain back** — answer the 3 check questions out loud (to your agent or a
   teammate). If you can't, re-read that session — that's the point.

Exact file names are kept in each session's file list for reference later, but
learning happens at story level first — deep code reading is optional, on request.

**Commands glossary (used everywhere below)**

```powershell
cd backend;  .venv\Scripts\Activate.ps1;  $env:PYTHONUTF8="1"   # backend shell rules
uvicorn app.main:app --reload        # dev backend  -> http://localhost:8000 (+ /docs)
python -m scripts.serve              # production: website + API + tunnel link
cd frontend; npm run dev             # dev frontend -> http://localhost:5173
pytest                               # backend tests        npm test   # frontend tests
```

---

## Session 1 — Big picture + folder structure + file map  ← start here

**Concept.** MyETSI is two programs in one folder (a *monorepo*):

- `frontend/` — what the student touches: React + TypeScript in the browser.
- `backend/` — the brain: Python/FastAPI server that runs speech models,
  the AI tutor, textbook search, accounts and Braille. The browser never runs
  the AI models and never sees API keys.
- `docs/`, `features.md`, `TEAMMATE_SETUP.md` — human documents, not code.
- `handoff/` — the zip you send teammates (gitignored, not part of the app).

```
myetsi/
├── CLAUDE.md              project law + decisions log (read first, always)
├── implementation.md      the original phase plan (1-9)
├── features.md            what it does, in plain words (shareable)
├── TEAMMATE_SETUP.md      setup instructions written for an AI agent
├── docs/                  TESTING.md, USER_TESTING.md, DEPLOYMENT.md,
│                          PERFORMANCE.md, BLIND_STUDENT_TEST_GUIDE.md, LEARNING_GUIDE.md (this file)
├── backend/               Python server  (see map below)
└── frontend/              React website (see map below)
```

**Backend map — `backend/app/`** (read top-to-bottom = outside-in):

| Folder/file | Job in one line |
|---|---|
| `main.py` | The app factory: loads models, mounts routers, security headers. Start here to see everything wired. |
| `core/config.py` | Every setting (model paths, limits, ports) with safe defaults; secrets come from `.env`. |
| `core/curriculum.py` | Grade 12 + the 6 subjects + languages/modes — the single source of truth. |
| `core/security.py`, `core/rate_limit.py`, `core/origins.py` | Password hashing/session helpers, per-minute request limiters, which origins may call/change state. |
| `api/` (auth, students, speech, conversation, session, library, ocr, braille, progress, errors) | Thin HTTP/WebSocket doors. One file per feature area; they validate input and call services — little logic lives here. |
| `schemas/` | Pydantic request/response shapes at the boundary (the contract with the frontend). |
| `services/` | The actual work: `speech_to_text.py`, `text_to_speech.py`, `ai_tutor.py`, `textbook_retrieval.py`, `document_processing.py`, `accounts.py`, `history.py`, `ocr.py`, `braille.py`, `study_material.py`, … |
| `services/asr|tts|llm|rag/` | Swappable engines behind interfaces (`base.py`): freococo ASR, MyanmarTTS, Whisper, Piper, SEA-LION adapter, e5 embedder, BM25. Vendored model code lives here too. |
| `models/` | SQLAlchemy tables (users, textbooks, chunks, quiz questions, progress…). Database ≠ AI models! |
| `db/` (`database.py`, `migrate.py`, `seed.py`) | Engine/session plumbing, Alembic migrations, seeding subjects. |
| `utils/` | Text/audio helpers: `speech_text.py` (numbers→Burmese words, English→transliteration), `myanmar.py`, `audio.py`. |
| `web.py` | Serves the built frontend + security/CSP headers in production. |
| `scripts/` (in `backend/scripts/`) | CLI tools: `download_models`, `textbooks`, `serve`, `backup_db`, `evaluate_*`, `helpers`, `make_handoff_bundle`, `smoke_test`. |

**Frontend map — `frontend/src/`** (read top-to-bottom = outside-in):

| Folder/file | Job in one line |
|---|---|
| `main.tsx`, `App.tsx` | Entry point + route table (`/`, `/learn`, `/study`, …). |
| `pages/` (Home, Learning, Study, History, Account, Library, NotFound) | One folder per screen; each page composes components/hooks. |
| `components/` (Layout, Tutor, VoiceControls, Form, Braille, AudioPlayer, Auth, PageHeading) | Reusable UI pieces. (`components/VoiceCommands/` is an empty leftover folder — the feature was deleted; good first archaeology find.) |
| `hooks/` | React logic: `useAudioRecorder` (mic), `useLearningSession` (WebSocket), `useAnswerAudio` (segment playback), `useReadAloud`, `useSpokenGuide`. |
| `services/` | Typed API clients: `api.ts` (REST + TTS), `learningSession.ts` (WebSocket + reconnect), `account.ts`, `library.ts`, `braille.ts`, `guideVoice.ts`, `preferences.ts` (localStorage), `conversationStore.ts` (sessionStorage). |
| `accessibility/` | The non-negotiables: `announcements.ts` + `LiveAnnouncer` (screen-reader speech), `keyboard.ts` (shortcuts), `earcons.ts` (beeps), `spokenGuide.ts` (guidance text). |
| `auth/` | Session state (`AuthProvider`): guest vs signed-in, applying the student's profile. |
| `i18n/` | react-i18next setup + `locales/{my,en}.json`. *All* user-facing strings live here — never hard-coded in components. |
| `test/` | Fake server/websocket/media mocks + axe helpers used by tests. |

**Test yourself:** open `frontend/src/App.tsx` — list the routes. Open
`backend/app/main.py` — find where each router is mounted. Say the 1-sentence
job of every folder above without looking.

**Explain back:** ① Why is the AI not in the browser? ② What is the difference
between `backend/app/models/` and `backend/models/`? ③ Name the 4 engine
folders and what each swaps.

## Session 2 — How frontend and backend talk

**Concept.** Two protocols: **REST** (JSON request→response: login, history
lists, `/api/speech/*`, `/api/braille/*`) and **WebSocket** (one long-lived
connection for the learning session: ask → streamed answer + audio segments).
In dev, Vite proxies `/api` and `/ws` to `:8000`; in production the backend
serves the built site itself (see Session 12).

**Files:** `frontend/src/services/api.ts`, `learningSession.ts`;
`backend/app/main.py` (CORS/origins), `backend/app/api/errors.py` (the
`{detail:{code,message}}` error contract every endpoint shares).

**Test yourself:** open `http://localhost:8000/docs` (dev mode) — try
`GET /api/health` and `GET /api/ai/curriculum`. In browser DevTools → Network,
watch a page load: which requests are JSON? Then ask a typed question and find
the WebSocket frames (`session.hello → ask_text → answer/audio/done`).

**Explain back:** ① REST vs WebSocket — when is each used here? ② What happens
on Wi-Fi drop mid-question? (reconnect + history resend) ③ Why does the
frontend use relative `/api/...` URLs?

## Session 3 — Ask by voice, end to end (the flagship trace)

**Concept, your high-level version made exact:**
mic → browser records → audio sent *as bytes over the WebSocket* → server
decodes (PyAV) + trims silence → Burmese ASR model outputs syllables → joined
text (+ tutor restates it, because ASR errs) → tutor answers → answer split into
sentence segments → each segment synthesized by MyanmarTTS → audio streamed back
**while later segments are still being made** → browser plays them gaplessly.

**Files in order:** `hooks/useAudioRecorder.ts` → `services/learningSession.ts`
(binary frame pairing) → `backend/app/api/session.py` (turn state machine,
interrupt/cancel) → `services/audio_processor.py` (decode, silence trim,
normalize) → `services/speech_to_text.py` → `services/asr/freococo_model.py`
(log-mel features, greedy CTC — read its header comments) →
`services/ai_tutor.py` → `services/text_to_speech.py` → back in browser:
`hooks/useAnswerAudio.ts` (queue, pause/resume/replay states).

**Test yourself:** ask by voice in a quiet room, then with noise; use
Alt+Shift+R/P/A, Escape mid-answer, and interrupt a thinking answer with a new
question. Watch the single INFO log line per turn (timings only, no content).

**Explain back:** ① Why can't the browser just call the ASR model itself?
② Where is the "restate the question" honesty trick implemented — prompt or
code? ③ Why stream segments instead of synthesizing the whole answer first?

## Session 4 — Ask by typing + English mode

**Files:** `components/Tutor/QuestionForm.tsx` (Enter/Shift+Enter, IME-safe),
`LanguageModeSwitch.tsx`, `services/asr/whisper.py`, `services/tts/piper_engine.py`,
`services/tutor_prompts.py` (English template), `api/speech.py`
(`?language=en`, `{language:"en"}`).

**Test yourself:** same question by voice and by typing, both languages; switch
answer-language mid-conversation; turn English voice models off in `.env`
(`ASR_EN_ENGINE=none`, `TTS_EN_ENGINE=piper`→`none`), restart, observe graceful
degradation.

**Explain back:** ① Why does typing exist if voice works? (ASR outputs Burmese
syllables only — no English words.) ② What does the app do when a model is
missing at startup?

## Session 5 — The tutor's brain: prompts, memory, honesty

**Files:** `services/tutor_prompts.py` (versioned system prompts: spoken style,
no Markdown/LaTeX, admit uncertainty, spoken-question recovery),
`services/ai_tutor.py` (validation, history capping, markdown stripping,
sentence-boundary trimming), `services/llm/` (interface + OpenAI-compatible
adapter; `<think>` stripping; error-code mapping), `hooks/useLearningSession.ts`
+ `services/conversationStore.ts` (guest history in sessionStorage).

**Test yourself:** follow-up questions; ask something false-premised and
off-topic; ask for a textbook page that doesn't exist; exceed rate limits
(5/min per student, 10/min global) and read the `Retry-After` behaviour.

**Explain back:** ① Where does conversation memory live for guests vs signed-in?
② Name 3 honesty rules and where each is enforced. ③ Why is the server
stateless about conversations?

## Session 6 — Textbooks & RAG (how answers get page numbers)

**Files:** `services/document_processing.py` (PDF text layer, OCR fallback,
Zawgyi rejection, chunking ≤700 chars by sentence/chapter/page, page-offset),
`services/textbook_ingestion.py`, `scripts/textbooks.py` (CLI), `models/textbook.py`
(chunks store embeddings as float32 bytes), `services/rag/e5_model.py` +
`embedder.py` ("query:/passage:" prefixes), `services/rag/lexical.py` (Burmese
syllable BM25), `services/textbook_retrieval.py` (hybrid RRF fusion, similarity
threshold, page-number questions, follow-up expansion, grounded decision).

**Test yourself:** `python -m scripts.textbooks list`; add a tiny `.txt` book
(`# Chapter 1` headings), ask a question only it answers, in Book mode vs Free
mode; run `scripts.evaluate_retrieval` on the sample questions.

**Explain back:** ① Why hybrid (dense + BM25) instead of embeddings alone?
② Who decides "grounded" — model or code? (Both: model cites `SOURCES:`, app
builds the citation from DB metadata.) ③ Why is the DB reloaded every 30 s?

## Session 7 — Study: summaries, quizzes, progress

**Files:** `models/study.py` + `progress.py`, `services/study_material.py`
(one AI call per ≤3,000-char part → JSON {summary, 3 questions}; invalid
questions dropped; options shuffled), `services/study_prompts.py`,
`services/quiz_answers.py` (letter/number/word/Burmese letter-name matching;
unclear ≠ wrong), `api/library.py`, `api/progress.py`,
`frontend/src/pages/Study/*` + `services/progress.ts` (server for signed-in,
sessionStorage fallback for guests).

**Test yourself:** prepare one small book via Library; read a summary with
pause/bookmark; take a quiz by button, by A–D keys, by Alt+Shift+1–4; answer
wrong, unclear ("banana"), and correct; reload mid-quiz.

**Explain back:** ① Why per-part generation instead of whole-book? ② How is
"unclear" different from "wrong", and why? ③ Where does resume state live?

## Session 8 — Photo OCR + Braille

**Files:** `services/ocr.py` + `api/ocr.py` (magic-byte sniffing, Tesseract
`mya+eng`, Zawgyi rejection), `components/Tutor/ImageQuestion.tsx` (extracted
text is *not* displayed — only the AI response; copy-to-box still works);
`services/braille.py` (liblouis table interpretation subset, BRF_TABLE,
40×25 wrapping), `api/braille.py`, `components/Braille/BrailleExport.tsx`.

**Test yourself:** photograph/screenshot a page → Explain and Copy flows;
export a summary to `.brf`, open in a Braille viewer; Grade 1 vs Grade 2 file
sizes on the same text.

**Explain back:** ① Why sniff magic bytes instead of trusting file extensions?
② What does a `.brf` need that Unicode Braille doesn't? ③ Why subset-
interpret liblouis tables instead of linking the library?

## Session 9 — Accounts, profiles, saved history

**Files:** `core/security.py` (Argon2id, session tokens = random bytes, only
SHA-256 stored, dummy-hash timing), `services/accounts.py`, `api/auth.py`
(CSRF via trusted Origin), `api/students.py` + `services/students.py`
(profile/password/delete), `services/history.py` (save-on-answer in the
WebSocket handshake, `saved` frames), `models/user.py` + `learning.py`,
frontend `auth/AuthProvider.tsx` (guest-safe: errors ⇒ guest).

**Test yourself:** register → ask → History → Continue conversation; wrong
password flows; turn "Save my history" off and verify nothing saves; delete a
conversation, all history, and (throwaway account) the account.

**Explain back:** ① Why opaque session cookie instead of JWT here? ② How is
"another student's id" answered? (404, not 403 — why?) ③ What breaks if the
DB is down at startup? (Guests still learn.)

## Session 10 — Accessibility system (the project's soul)

**Files:** `accessibility/announcements.ts` + `LiveAnnouncer.tsx` (polite vs
assertive regions; answer text spoken only when no audio), `earcons.ts`
(rising/falling/error beeps), `keyboard.ts` (Alt+Shift combos, `event.code` so
Myanmar layouts work), `spokenGuide.ts` + `hooks/useSpokenGuide.ts` +
`services/guideVoice.ts` (page intros, focus descriptions without role words,
Burmese key names အန်းတား/တက်ဘ်/စပေ့ဘား, 60/min TTS quota + server cache),
`i18n/locales/*.json` (all strings), `semantic HTML` everywhere (Session 1 map).

**Test yourself:** guidance ON, Tab the whole site; guidance OFF + NVDA;
Alt+Shift modifiers vs bare letters with NVDA quick-nav on; 400% zoom (320px)
reflow; every control has a name a screen reader would say.

**Explain back:** ① Why Alt+Shift instead of single-key shortcuts? ② Why is
the conversation list *not* a live region? ③ What happens when two voices
would overlap?

## Session 11 — Database, migrations, backups

**Files:** `backend/app/models/base.py` (UUID PKs), `db/database.py`,
`db/migrate.py`, `db/seed.py`, `alembic/` (version history — read the newest
migration), `scripts/backup_db.py` (online backup API, keep-14), and the live
file `backend/data/myetsi.db` (open it with any SQLite browser to *see* tables).

**Test yourself:** `alembic current`; make a throwaway schema change in a
branch → `alembic revision --autogenerate` → review the generated migration →
`upgrade`/`downgrade`; run a backup and restore it to a temp file.

**Explain back:** ① Why migrations instead of editing tables by hand?
② What is stored as BLOB and why? ③ Why is SQLite acceptable here (single
laptop, Phase 9 decision)?

## Session 12 — Hosting: serve script, tunnel, security headers

**Files:** `scripts/serve.py` (build frontend → backup DB → uvicorn 127.0.0.1
2 threads → cloudflared quick tunnel → waits for public URL), `app/web.py`
(static serving, `/assets` immutable cache, CSP `media-src blob:`, nosniff/
DENY/no-referrer, `/api/*` no-store, `APP_ENV=production` hides `/docs`),
`core/origins.py` (same-origin acceptance because tunnel hostnames rotate).

**Test yourself:** `python -m scripts.serve`; open the tunnel URL on your
phone; view-source check CSP; confirm `/openapi.json` 404s in production;
stop with Ctrl+C and confirm processes exit (incl. keep-awake release).

**Explain back:** ① Why this laptop + tunnel instead of free cloud hosting?
(Decision log: ~1.1 GB memory need vs 512 MB free tiers.) ② What does the
tunnel change about privacy? (Cloudflare terminates TLS.) ③ Why
`--proxy-headers` trust only 127.0.0.1?

## Session 13 — Testing & debugging like an engineer

**Files/concepts:** `backend/tests/` (pytest, fake engines, `account_fixtures`),
`frontend/src/test/` (fakeServer/fakeWebSocket/mediaMocks — note fetch is
stubbed to *never answer* by default), `frontend/e2e/` (Playwright + axe on the
production build, desktop + Pixel 7), `scripts/evaluate_*` (ASR/TTS/retrieval/
LLM quality reports that feed decisions), `docs/TESTING.md` (manual guide),
`docs/BLIND_STUDENT_TEST_GUIDE.md` (student-perspective script).

**Test yourself:** break something small on a branch (wrong error code) and
watch exactly which tests catch it; run one e2e spec; read `git log --oneline`
of the last 10 commits and narrate each change in one sentence.

**Explain back:** ① Unit vs e2e — what can each *not* prove? ② Why do tests
fake the models/AI instead of calling SEA-LION? ③ Your personal bug-report
format (page, steps, expected, actual, setup) — from the blind-student guide.

## Session 14 — Glossary + your first change

**Glossary to own:** REST, WebSocket/frame, CORS/CSRF, CSP, ASR/TTS/STT,
CTC/greedy decoding, embedding/cosine/BM25/RRF, RAG/chunk, grounding/citation,
session cookie vs JWT, Argon2id, migration, UUID, semaphore/concurrency,
blob URL, live region, focus management, axe, golden-path smoke test.

**Final exercise:** pick one small real change (e.g. a new Burmese string, a
hint wording fix, a log line). Do it the project way: branch → edit →
`pytest`/`npm test`/`typecheck`/`lint` → manual check with keyboard +
screen reader → update `CLAUDE.md` decisions if behaviour changed → commit
message in the house style. You are now maintaining MyETSI, not just visiting it.

---
*Progress tracker — mark each session done and date it:*
S1 ☑ (2026-12-13) · S2 ☑ (2026-12-13) · S3 ☐ · S4 ☐ · S5 ☐ · S6 ☐ · S7 ☐ · S8 ☐ · S9 ☐ · S10 ☐ · S11 ☐ · S12 ☐ · S13 ☐ · S14 ☐
