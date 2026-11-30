# SOFTWARE IMPLEMENTATION PLAN — PART 2
## MyETSI: Voice Menu, Learning Modes, Summaries, Quizzes and Progress

**Continues:** [implementation.md](implementation.md) (Phases 1–9, implemented)
**Covers:** Phases 10–16
**Status:** Plan only. Nothing in this document is implemented yet.
**Development approach:** Free and open-source first, zero budget, same stack as Phases 1–9
**Workflow:** Same rules as implementation.md section 9 and CLAUDE.md. Build one phase at a time and one task at a time. Test each task, then get the user's approval before starting the next.

---

# 1. WHAT WE ARE ADDING

## 1.1 Summary

Today a student can speak a Burmese question in one Grade 12 subject and hear a Burmese answer. Part 2 turns MyETSI into a study tool that can be used by voice from start to finish.

1. **Voice menu with 7 choices.** After signing in or choosing guest mode, the student hears a menu recorded in our own voice and answers by speaking.
   - 1 = **Free questions**: ask anything, not limited to a textbook.
   - 2–7 = the six Grade 12 subjects: **Myanmar, English, Mathematics, Physics, Chemistry, Biology**.
2. **Subject mode answers from the textbook only.** If the book does not cover the question, the tutor says so and suggests Free questions.
3. **Summarize.** The student can ask for a summary of one page, a page range, a chapter, or the whole book.
4. **Quiz.** The student can take a quiz on one chapter or part, answering by voice (က / ခ / ဂ / ဃ) or with keys 1–4.
5. **Progress and resume.** Signed-in students continue where they stopped: the same subject, chapter, summary position or quiz question.
6. **Guest mode stays.** Guests can use everything. Their progress lasts only while the browser tab is open.

## 1.2 What does not change

- Accessibility rules, privacy rules and AI honesty rules from CLAUDE.md.
- Speech recognition (freococo/myanmar_asr), the Burmese voice (MyanmarTTS), textbook search (e5-small + BM25), and the LLM (SEA-LION through the `LanguageModel` interface).
- Accounts (username + password, Argon2id, httpOnly cookie) and the existing history pages.
- Hosting: the laptop + Cloudflare quick tunnel, with SQLite and backups.
- Login stays **typed**, using the screen reader. Usernames are ASCII and the ASR only outputs Burmese syllables, so voice login is not possible.

---

# 2. USER FLOW

```
Home page
  ├─ [Sign in] → login form (typed) → success
  └─ [Start as guest]
        │   This tap is the user gesture: it unlocks audio playback (existing silent-WAV
        │   unlock) and lets the browser ask for microphone permission.
        ▼
Start page (/start)
  ├─ Signed in and has a resume point:
  │     "Last time you were on Biology, chapter 3 quiz, question 4.
  │      Say 'continue', or choose something new."
  ▼
Main voice menu (recorded prompt)
  "Say a number or a name. 1 Free questions, 2 Myanmar, 3 English, 4 Mathematics,
   5 Physics, 6 Chemistry, 7 Biology."
  │  Listens for up to 8 s; stops 2 s after speech ends (existing auto-stop).
  ├─ Clear match      → "Biology." → subject menu
  ├─ Unclear match    → "Did you mean Biology? Say yes or no."
  ├─ No speech        → repeat the menu once
  └─ No speech again  → "You can also choose on the screen." Focus moves to
                         7 large buttons. Keys 1–7 also work.
  ▼
Subject menu: "1 Ask a question, 2 Summarize, 3 Quiz"
  ├─ Ask        → Learning page in textbook-only mode for that subject
  ├─ Summarize  → "Which chapter? Say a number, or say 'whole book'." → Summary player
  └─ Quiz       → "Which chapter? Say a number." → Quiz page

Free questions → Learning page in free mode (no textbook search)
```

**Rules for every step:**
- Nothing plays before the student's own tap.
- **Escape** stops the current prompt. Every voice step also has buttons and number keys, so the student is never stuck in voice-only mode.
- Every prompt also has a matching live-region text (short status, not the full prompt, so the screen reader does not talk over the recording).
- A setting **"Voice menu on/off"** skips straight to the button menu for students who prefer their screen reader.

---

# 3. FREE TOOLS CHECK

| Part | Tool | Cost | Status |
|---|---|---|---|
| Speech recognition (menu, questions, quiz answers) | freococo/myanmar_asr, local CPU | Free | Exists |
| Burmese voice for answers, summaries and quiz questions | MyanmarTTS, local CPU | Free | Exists |
| Menu prompts in our own voice | Audacity (record and edit), files served by the backend | Free | New |
| Choosing a menu item from speech | Python syllable matching, no AI | Free | New |
| Answers, summaries, quiz generation | SEA-LION v4.5 27B free API | Free (10 requests/min) | Exists |
| Textbook search | multilingual-e5-small + BM25, local | Free | Exists |
| PDF text, optional OCR | pypdfium2, Tesseract `mya` | Free | Exists |
| Accounts, progress, quizzes | FastAPI + SQLAlchemy + SQLite | Free | Exists / extended |
| Hosting | Laptop + Cloudflare quick tunnel | Free | Exists |
| Tests | pytest, Vitest, Playwright, axe-core | Free | Exists |

**Conclusion:** Every feature can be built with free tools. The limits are the AI quota, getting the real textbooks, human time (recording, teacher review) and laptop uptime. See section 9.

**Key design decision:** chapter summaries and the quiz question bank are made **ahead of time** by scripts, then stored and reviewed by a teacher. This means:
- Students wait no time for them.
- They use no SEA-LION quota while students are studying.
- A teacher can check them before students hear them.
- Their speech audio can be cached, so the laptop CPU is not spent on the same sentences again.

---

# 4. ARCHITECTURE CHANGES

## 4.1 New backend files

```
backend/app/
  utils/myanmar_numbers.py      # Burmese digits and number words -> int; "အခန်း ၃", page ranges
  services/voice_menu.py        # VoiceMenuService: match a transcript to a menu choice
  services/learning_modes.py    # free vs subject (textbook-only) rules
  services/summaries.py         # SummaryService: read stored summaries, live page-range summary
  services/quiz.py              # QuizService: attempts, next question, check answer, score
  services/progress.py          # ProgressService: chapter progress, resume point
  services/audio_cache.py       # cache MyanmarTTS WAVs for fixed text (summaries, quiz questions)
  api/voice.py                  # POST /api/voice/choose
  api/textbooks.py              # GET chapters for a subject
  api/progress.py               # GET progress, GET resume point, POST guest import
  models/chapter.py             # chapters table
  models/study.py               # summaries, quiz_questions, quiz_attempts, quiz_answers,
                                # chapter_progress, learning_state
backend/scripts/
  summaries.py                  # generate / list / show / approve / edit summaries
  quizzes.py                    # generate / list / show / approve / edit / disable questions
  chapters.py                   # list and fix chapter titles and page ranges
  evaluate_voice_menu.py        # menu accuracy on recorded clips
```

`app/api/session.py` gains new message types (section 6). The tutor keeps using `AITutorService` and `TextbookRetrievalService`.

## 4.2 New frontend files

```
frontend/public/voice/my/       # our recorded prompts (section 7, Phase 12)
frontend/src/
  pages/Start/StartPage.tsx         # voice menu + button fallback (/start)
  pages/Summary/SummaryPage.tsx     # summary player (/summary)
  pages/Quiz/QuizPage.tsx           # quiz (/quiz)
  pages/Progress/ProgressPage.tsx   # progress per subject (/progress)
  hooks/useVoiceMenu.ts             # prompt -> listen -> match -> confirm/retry/fallback
  hooks/usePromptAudio.ts           # play recorded prompts (reuses the audio unlock)
  components/Menu/ChoiceList.tsx    # large buttons, number keys
  components/Quiz/QuestionCard.tsx
  services/voice.ts, services/progress.ts, services/guestProgress.ts
```

## 4.3 Interfaces stay swappable

As in Phases 1–9, callers depend on interfaces:
- `VoiceMenuService.match(transcript, menu) -> MenuMatch`
- `SummaryService.get(scope) -> Summary`
- `QuizService.check(attempt, answer) -> Feedback`

The LLM is still behind `LanguageModel`, so the generation scripts can use another free model without code changes.

---

# 5. DATABASE CHANGES

All tables follow the existing rules: UUID primary keys, foreign keys, indexes, and student rows filtered by the signed-in user's id in every query. Deleting a user cascades to all their rows. New Alembic migration for each phase.

## 5.1 chapters (Phase 10)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| textbook_id | FK textbooks, CASCADE | |
| number | int | Chapter number as printed; unique with textbook_id |
| title | text | |
| first_page, last_page | int | Printed page numbers |
| position | int | Order in the book |

`textbook_chunks` gets a nullable `chapter_id` FK. The existing `chapter` text column is kept, so retrieval and citations do not change.

## 5.2 summaries (Phase 13)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| scope | text | `chapter`, `book`, `pages` (CHECK) |
| textbook_id | FK textbooks, CASCADE | |
| chapter_id | FK chapters, CASCADE, nullable | |
| first_page, last_page | int, nullable | For `pages` scope |
| content | text | Spoken style, NFC, no Markdown |
| source_hash | text | Hash of the chunks used; changes if the book is re-ingested |
| model, prompt_version | text | |
| reviewed | bool, default false | Set by a teacher via the CLI |
| created_at, updated_at | timestamps | |

## 5.3 quiz_questions, quiz_attempts, quiz_answers (Phase 14)

**quiz_questions:** id, textbook_id, chapter_id, `type` (`mcq` / `true_false`), question, options (JSON list of 4 or 2), correct_index, explanation, source_page, model, prompt_version, reviewed (bool), active (bool), created_at.

**quiz_attempts:** id, user_id (CASCADE), chapter_id, question_ids (JSON, the order the student gets), current_index, score, total, started_at, finished_at (nullable).

**quiz_answers:** id, attempt_id (CASCADE), question_id, given_index (nullable = skipped), correct (bool), answered_at. Unique (attempt_id, question_id).

## 5.4 chapter_progress and learning_state (Phase 15)

**chapter_progress:** id, user_id (CASCADE), chapter_id (CASCADE), status (`not_started` / `in_progress` / `completed`), summary_position (segment index), summary_finished_at, quiz_best_score, quiz_last_score, quiz_attempt_count, updated_at. Unique (user_id, chapter_id).

**learning_state:** one row per user (unique user_id). Holds mode (`free` / `subject`), subject_id, activity (`ask` / `summary` / `quiz`), chapter_id, quiz_attempt_id, position, updated_at. This is the "continue" point.

**student_profiles:** new column `voice_menu` (bool, default true).

**conversations:** new column `mode` (`free` / `subject`, default `subject`), so history shows which mode a conversation used.

---

# 6. API AND WEBSOCKET ADDITIONS

## 6.1 REST

| Method and path | Purpose |
|---|---|
| `POST /api/voice/choose?menu=main\|subject\|chapter\|yes_no` | Raw audio body, as in `/api/speech/transcribe`. Returns `{choice, confidence, alternatives}`. The transcript is not logged. |
| `GET /api/textbooks/{subject}/chapters` | Chapters with number, title and pages, for the chapter menu |
| `GET /api/progress` | Per subject: chapters with status and scores (401 for guests) |
| `GET /api/progress/resume` | The student's `learning_state` as a sentence-ready object, or null |
| `POST /api/progress/import` | After registering, import the guest progress from the browser (validated; optional, decision D6) |

## 6.2 WebSocket `/ws/learning-session` (new message types)

**Client → server**
- `start` gains `mode: "free" | "subject"`. `subject` is optional in free mode.
- `summarize {scope, chapter_id?, first_page?, last_page?, position?}`
- `quiz_start {chapter_id, count?}`, `quiz_resume {attempt_id}`
- `quiz_answer {index?}`, or `quiz_answer_audio` followed by one binary frame
- `quiz_repeat`, `quiz_skip`, `quiz_stop`

**Server → client**
- `summary {text, segments, reviewed, sources}`, then the existing `audio` + binary frames
- `quiz_question {attempt_id, index, total, question, options, reviewed}`, then audio
- `quiz_feedback {correct, correct_index, explanation, page}`, then audio
- `quiz_end {score, total}`
- New error codes: `not_in_textbook`, `no_textbook_yet`, `chapter_not_found`, `no_quiz_questions`, `summary_not_ready`, `answer_not_understood`

Existing behavior is kept for these messages too: every turn message carries `turn`, a new action cancels the running one, and Origin is checked.

---

# 7. PHASE-BY-PHASE IMPLEMENTATION PLAN

---

# PHASE 10: Real Textbooks and Chapters

**Goal:** Load the real Grade 12 textbooks and give every chapter a real id that summaries, quizzes and progress can use.

### Task 10.1: Get the textbooks (team task)
- Get a legal copy of each of the six Grade 12 textbooks, and write down where each one came from.
- Check whether each PDF has a text layer. If a book is scanned, use Tesseract `mya` OCR and plan time for manual cleanup.
- Reject Zawgyi text (the existing check does this).

### Task 10.2: chapters table
- Add the `chapters` model and an Alembic migration, plus `textbook_chunks.chapter_id`.
- Fill it in during ingestion from the chapter headings that `document_processing.py` already detects.
- Backfill the chapters for books that are already ingested.

### Task 10.3: Chapter fixing CLI
- `python -m scripts.chapters list <textbook_id>` and `python -m scripts.chapters set <chapter_id> --title ... --pages 12-30`, because heading detection will not be perfect on real books.

### Task 10.4: Burmese number parsing
- `app/utils/myanmar_numbers.py` turns these into numbers:
  - digits ၀–၉
  - number words (တစ်, နှစ်, သုံး, … ဆယ်, နှစ်ဆယ်…)
  - "အခန်း ၃" → chapter 3
  - "စာမျက်နှာ ၄၅ မှ ၅၀" → pages 45–50
- The parser accepts ASR-style mistakes, such as missing tone marks.

### Task 10.5: Chapters API
- `GET /api/textbooks/{subject}/chapters`.

### Task 10.6: Retrieval check on real books
- Ingest all six books.
- Write about 20 real questions per subject.
- Run `python -m scripts.evaluate_retrieval`.

### Deliverables
- Six real textbooks ingested, with checked chapters.
- The `chapters` table, the CLI, the number parser and the chapters API, each with tests.
- A retrieval report on the real books.

### Acceptance Criteria
- Each subject has at least one real textbook.
- A teacher confirms the chapter titles and page ranges.
- The number parser passes tests with digits, words and common ASR errors.
- Retrieval finds the right page for most of the test questions (target agreed with the user after the first run).

---

# PHASE 11: Free Mode and Textbook-Only Subject Mode

**Goal:** Support the two kinds of questions, "ask anything" and "answer from this book only".

### Task 11.1: Mode in the session
- `start.mode` = `free` or `subject`, and the new `conversations.mode` column.
- In free mode, `subject` is optional.

### Task 11.2: Free mode prompt
- A new system prompt version for free mode. It has no textbook search, keeps the honesty rules (never claim a textbook), and keeps the spoken style.
- Free-mode answers always say "not checked against a textbook".
- Only the question text is sent to the LLM, as before.

### Task 11.3: Textbook-only rule
- In subject mode, if retrieval finds **no candidate passages**, reply with a fixed message without calling the LLM (this saves quota): *"This is not in the <subject> textbook. Say 'free questions' to ask it generally."*
- If passages were found but the model answers `SOURCES: none`, replace its answer with the same message.
- If a subject has no textbook loaded yet, the reply is `no_textbook_yet` with a clear Burmese message.

### Task 11.4: Learning page
- Show and announce the current mode.
- Add a "Switch to free questions" button next to the not-in-textbook message.

### Deliverables
- Both modes over WebSocket and REST, with tests for each rule.
- Updated prompts with new `prompt_version` values.

### Acceptance Criteria
- In subject mode, an answer is never given without a textbook source.
- Questions not covered by the book make no LLM call.
- Free mode works with no subject selected.
- History shows each conversation's mode.

---

# PHASE 12: Voice Menu

**Goal:** After sign-in or "Start as guest", the student chooses everything by voice, with buttons and keys as a fallback.

### Task 12.1: Write and record the prompts (team task)
- Write the Burmese text for each prompt. A native speaker checks it.
- Record in a quiet room with Audacity, in one voice, with even loudness. Export as mono MP3 or OGG.
- Save the files to `frontend/public/voice/my/`. If a file is missing, the page uses pre-generated MyanmarTTS audio instead.
- Prompt list:

| File | Content |
|---|---|
| `welcome` | Welcome to MyETSI |
| `resume` | "Last time you were on … Say 'continue' or choose something new." (fixed part only; subject/chapter played from short clips) |
| `main_menu` | The 7 choices |
| `subject_menu` | Ask / Summarize / Quiz |
| `chapter_menu` | "Which chapter? Say a number, or 'whole book'." |
| `choice_1` … `choice_7` | Each choice's name, used for confirmation ("Biology.") |
| `did_you_mean` | "Did you mean …? Say yes or no." |
| `not_heard` | "I did not hear you. Here is the menu again." |
| `fallback` | "You can also choose on the screen." |
| `numbers_1` … `numbers_20` | Numbers, for chapters and question numbers |

### Task 12.2: VoiceMenuService (backend)
- `match(transcript_syllables, menu) -> MenuMatch(choice, confidence, alternatives)`.
- It recognises numbers (from 10.4), subject names and short forms, "yes" / "no", "continue", "whole book".
- Matching is fuzzy at the syllable level (tone marks ignored, small edit distance), because the ASR often drops or changes syllables.
- Thresholds: a high score is a direct choice, a middle score asks "did you mean", and a low score counts as not understood.
- Tests use real ASR-style mistakes.

### Task 12.3: `POST /api/voice/choose`
- Reuses the existing audio checks, decoding and ASR, then calls `VoiceMenuService`.
- Rate limited. The transcript is never logged or stored.

### Task 12.4: Start page and `useVoiceMenu` hook
- A state machine: `prompt → listening → matching → (confirm | did_you_mean | retry | fallback)`.
- Uses the existing recorder with 2 s silence auto-stop, the earcons and the live-region announcer.
- No speech within 8 s → retry once → fallback: focus moves to the button list.
- Escape stops the prompt. Keys 1–7 choose at any time.

### Task 12.5: Entry points
- After a successful login, go to `/start`. Home gets a "Start as guest" button.
- Both taps unlock audio and ask for the microphone.
- If the microphone is denied, go straight to the button menu with a clear message.

### Task 12.6: Subject and chapter menus
- The same hook with the `subject` and `chapter` menus.
- The chapter list comes from `GET /api/textbooks/{subject}/chapters`.

### Task 12.7: Voice menu setting
- `student_profiles.voice_menu` for signed-in students (Settings page), `localStorage` for guests.

### Deliverables
- The recorded prompts, `VoiceMenuService`, `/api/voice/choose`, the Start page, and the three menus.
- Unit tests, plus Playwright journeys for voice choice (fake backend), silence → fallback, and keyboard-only use.

### Acceptance Criteria
- A blind student can get from Home to any subject's Ask / Summarize / Quiz using only voice.
- The same is possible with only the keyboard, or only touch with TalkBack.
- Silence never leaves the student stuck. The fallback always comes after the second silent try.
- The menu choice is correct for most clips in `evaluate_voice_menu` (target agreed after the first recordings).
- axe audits pass on the new pages.

---

# PHASE 13: Summaries

**Goal:** Spoken summaries of a page range, a chapter or the whole book.

### Task 13.1: summaries table and SummaryService
- Model, migration and a read service.
- Unreviewed summaries are spoken with the note "not yet checked by a teacher".

### Task 13.2: Generation script (made ahead of time)
- `python -m scripts.summaries generate --subject biology [--chapter 3]`.
- Map step: groups of chunks (about 3,000 characters) → short partial summaries.
- Reduce step: partial summaries → one chapter summary (spoken style, about 8–15 sentences, only from the text, mentions the pages).
- Book summary: built from the chapter summaries.
- The script waits between calls to stay under 10 requests per minute, and it can be stopped and resumed.
- It checks `source_hash` and remakes summaries when a book is re-ingested.
- The new summary prompt lives in `tutor_prompts.py` with its own version.

### Task 13.3: Teacher review CLI
- `scripts.summaries list`, `show <id>`, `edit <id>` (opens a text file), `approve <id>`.

### Task 13.4: Live page-range summaries
- Up to 5 pages, one LLM call. The result is stored with scope `pages`, so the same request is not paid for twice.
- Requests over 5 pages are refused with a message suggesting the chapter summary.

### Task 13.5: Audio cache
- `audio_cache.py` saves MyanmarTTS WAVs for fixed text (summary segments), keyed by a hash of the text, voice and settings, in `backend/data/audio_cache/` (git-ignored).
- Summaries play at once instead of waiting for the CPU.

### Task 13.6: WebSocket `summarize` and Summary page
- Reuses the segment streaming and the audio queue.
- Controls: pause/resume, previous/next part, play from the start.
- The current segment index is saved for resume (Phase 15).

### Deliverables
- Stored summaries for every chapter of every loaded book.
- Review CLI, live page-range summaries, cached audio and the Summary page.

### Acceptance Criteria
- A chapter summary starts playing within a few seconds and uses no LLM call.
- Every summary says which pages it covers, and only from the database.
- A teacher has reviewed at least the summaries used in user testing.
- Pause, resume and next/previous work by voice, keyboard and touch.

---

# PHASE 14: Quizzes

**Goal:** Spoken chapter quizzes, answered by voice or keys and scored with no AI call.

### Task 14.1: Quiz tables
- Models and migration for `quiz_questions`, `quiz_attempts` and `quiz_answers`.

### Task 14.2: Question generation script
- `python -m scripts.quizzes generate --subject biology --chapter 3 --count 15`.
- The model must return JSON. Pydantic checks it: question, 4 options, correct index, explanation, source page.
- Questions are rejected when the correct answer is not supported by the chapter text, or when they duplicate another question.
- Options are shuffled. The script respects the quota and can be resumed.

### Task 14.3: Review CLI
- `scripts.quizzes list`, `show`, `edit`, `approve`, `disable`.
- By default students only get **reviewed** questions (decision D4).

### Task 14.4: QuizService
- Starts an attempt with N random active questions from the chapter (default 10).
- Moves to the next question and checks the answer locally.
- Supports skip and finish, and works out the score.
- Guests get the same logic, held in memory on their WebSocket connection, and nothing is stored.

### Task 14.5: Voice answers
- `VoiceMenuService` with a `quiz` menu understands:
  - က / ခ / ဂ / ဃ
  - numbers 1–4
  - true / false words
  - "repeat", "skip", "stop"
- Not understood → "Please say က, ခ, ဂ or ဃ" (with a retry limit).

### Task 14.6: WebSocket quiz messages
- `quiz_start`, `quiz_question` + audio, `quiz_answer` / `quiz_answer_audio`, `quiz_feedback` + audio, `quiz_end`.
- Question and option audio comes from the audio cache.

### Task 14.7: Quiz page
- Hear the question, then answer by voice, keys 1–4 or buttons.
- **Alt+Shift+A** repeats the question.
- Feedback is announced: "Correct" or "The answer is ခ, see page 45".
- At the end: the score, then a list of wrong answers to review.

### Task 14.8 (optional, later): short-answer questions
- Marked by the LLM, so they use quota. Only add them if the multiple-choice version works well and the quota allows.

### Deliverables
- A reviewed question bank per chapter, QuizService, voice answers, the WebSocket messages and the Quiz page, with tests.

### Acceptance Criteria
- A student can finish a 10-question quiz using only voice, and again using only the keyboard.
- Marking makes no LLM call.
- Every question gives its source page.
- An unclear spoken answer is never marked wrong. The student is asked again.

---

# PHASE 15: Progress and Resume

**Goal:** Signed-in students see their progress and continue where they stopped. Guests keep progress while the tab is open.

### Task 15.1: Tables
- Models and migration for `chapter_progress` and `learning_state`.
- They are included in "delete all history" and in account deletion (cascade).

### Task 15.2: ProgressService
- Updated on events:
  - summary started, position, finished
  - quiz started, answered, finished
  - mode or subject chosen
- Completion rule (decision D5): a chapter is **completed** when its summary was heard to the end **and** the best quiz score is at least 70%.

### Task 15.3: Progress API
- `GET /api/progress` and `GET /api/progress/resume`.

### Task 15.4: Resume in the voice menu
- If a resume point exists, the Start page plays the `resume` prompt first.
- "Continue" opens the exact activity: the summary at its saved segment, or the quiz at its current question.

### Task 15.5: Progress page
- Headings per subject, chapters listed with status and scores.
- A spoken overview: "You completed 3 of 10 Biology chapters."
- Reachable from the header and from the voice menu.

### Task 15.6: Guest progress
- `services/guestProgress.ts` keeps progress in `sessionStorage`, which matches the existing shared-computer rule.
- When a guest registers, MyETSI offers to keep their progress (`POST /api/progress/import`, decision D6).

### Task 15.7: Privacy setting
- Progress follows the existing **Save my history** setting (decision D7). If it is off, no progress is stored.

### Deliverables
- Progress tables, service, API, resume prompt, Progress page and guest progress, with tests (including other-student 404 checks).

### Acceptance Criteria
- After closing the browser and signing in on another device, "continue" returns to the same quiz question or summary part.
- A guest's progress is gone after closing the tab.
- A student can never see another student's progress.
- Deleting history or the account removes all progress.

---

# PHASE 16: Testing, Review and Release

**Goal:** Prove the new features work for real blind students within the free limits.

### Task 16.1: Automated tests
- Backend pytest for every new service and endpoint.
- Vitest for the hooks and pages.
- Playwright journeys: voice menu → quiz, voice menu → summary, silence fallback, keyboard only, Pixel 7 profile.

### Task 16.2: Voice menu evaluation
- Record consented clips of students saying the menu choices and quiz letters, in quiet and noisy rooms.
- `python -m scripts.evaluate_voice_menu` reports accuracy per choice. Adjust the thresholds and the short forms from the results.

### Task 16.3: Quota check
- Simulate 10–20 students at once. Confirm that summaries and quizzes use no LLM calls and that only Ask/Free questions use quota.
- Confirm the busy message appears before SEA-LION refuses.

### Task 16.4: Content review
- A teacher finishes reviewing the summaries and quiz questions.
- A native speaker reviews the prompt recordings and the new UI strings.

### Task 16.5: Screen reader and device checks
- NVDA on Windows and TalkBack on a real Android phone over mobile data through the tunnel.

### Task 16.6: User testing
- Sessions with blind students using the existing `docs/USER_TESTING.md` kit, extended with the voice menu, summary and quiz tasks.

### Task 16.7: Documentation
- Update `features.md`, `docs/TESTING.md`, `docs/USER_TESTING.md` and the CLAUDE.md decisions log.

### Acceptance Criteria
- All automated tests are green, and lint, typecheck and build are clean.
- Blind students complete the main tasks (choose a subject, hear a summary, finish a quiz, continue later) without sighted help.
- The service stays within the SEA-LION free limit during a class-sized test.

---

# 8. DECISIONS NEEDED BEFORE STARTING

Each decision is asked and confirmed before the phase that needs it (CLAUDE.md rule 3).

| # | Decision | Recommendation | Needed by |
|---|---|---|---|
| D1 | Where the official textbooks come from, and whether we may use them | Get written permission or use officially published free copies | Phase 10 |
| D2 | Which model makes the summaries and quizzes ahead of time | SEA-LION (already used). Textbook text has no student data, so another free model may be used if the textbook licence allows sending the text to it | Phase 13 |
| D3 | Who records the menu voice | One team member with a clear voice, recorded in one session | Phase 12 |
| D4 | Do students get unreviewed quiz questions? | No, only reviewed ones. Unreviewed summaries may be used with a spoken note | Phase 14 |
| D5 | When is a chapter "completed"? | Summary heard to the end and best quiz score ≥ 70% | Phase 15 |
| D6 | Import guest progress when registering? | Yes, after the student agrees | Phase 15 |
| D7 | Does progress follow "Save my history"? | Yes, one setting keeps it simple | Phase 15 |
| D8 | Number of quiz questions per attempt | 10 | Phase 14 |
| D9 | Maximum pages for a live summary | 5 | Phase 13 |

---

# 9. RISKS AND HOW WE HANDLE THEM

| Risk | Effect | How we handle it |
|---|---|---|
| SEA-LION free quota (10 requests/min, one trial key) | Students wait or get "busy" messages | Summaries and quizzes are made ahead of time; not-in-textbook questions make no call; existing rate limits; the `LanguageModel` interface lets us switch to another free model |
| SEA-LION terms let it use inputs | Privacy | Only question text is sent, never names (existing rule) |
| No legal textbook copies, or scanned books | Textbook-only mode has nothing to use | Get permission early (D1); OCR + manual cleanup; `no_textbook_yet` message |
| ASR mishears menu choices | Wrong subject opens | Fuzzy matching, "did you mean", buttons and keys always available |
| Wrong AI summaries or quiz answers | Students learn wrong facts | Teacher review, source pages, "not checked" notes |
| Slow MyanmarTTS on the laptop | Long waits | Audio cache for fixed text; existing segment streaming |
| Laptop off, or the tunnel address changes | Site unavailable | Known limit of the free setup; share the new link each time; revisit hosting later |
| Recorded prompts get out of date | The voice says the wrong thing | Prompt list kept in this document; MyanmarTTS fallback for missing files |

---

# 10. BUILD ORDER

1. **Phase 10:** real textbooks and chapters. Everything else depends on it.
2. **Phase 11:** free mode and textbook-only mode. A small change with quick value.
3. **Phase 12:** voice menu. Recording (12.1) can start in parallel with Phases 10–11.
4. **Phase 13:** summaries.
5. **Phase 14:** quizzes.
6. **Phase 15:** progress and resume. It needs the summary and quiz events.
7. **Phase 16:** testing, review and release.

For each phase:
1. Explain its tasks, dependencies, expected files and acceptance criteria.
2. Get approval.
3. Build one task at a time with tests.
4. Show the result.
5. Wait for the user's OK.
6. Update the docs.
7. Commit only when the user asks.

---

# 11. SUCCESS CRITERIA FOR PART 2

1. A blind student can choose Free questions or any of the six subjects by voice, and is never stuck if voice fails.
2. Subject-mode answers come only from the textbook, with real page references.
3. The student can hear a summary of a page range, a chapter or the whole book.
4. The student can take a chapter quiz by voice and hear the score.
5. A signed-in student can continue exactly where they stopped, on any device.
6. Guests can use every feature without an account.
7. Everything runs on free tools within the free AI quota for a class-sized group.
8. Real visually impaired students complete these tasks in user testing.

**Build accessibility first. Build intelligence second. Expand educational capabilities third.**
