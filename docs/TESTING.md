# MyETSI testing guide: Phases 3-8

This guide covers how to start the app, run the automated tests, and check each phase by hand.
Every manual check is done **the way a blind student uses the site**: keyboard only, with a
screen reader (NVDA on Windows, TalkBack on Android).

---

## 0. One-time setup

```powershell
# Backend
cd C:\Users\paing\Desktop\Projects\myetsi\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m scripts.download_models     # speech recognition, MyanmarTTS, e5 embeddings (~720 MB)

# backend\.env (copy from .env.example), then set:
#   LLM_API_KEY=<your SEA-LION key>
#   SEALION_API_KEY=<the same key>       (only for the model comparison script)

# Frontend
cd ..\frontend
npm install
```

## 1. Start the app

Two PowerShell windows:

```powershell
# Window 1: backend (http://localhost:8000)
cd C:\Users\paing\Desktop\Projects\myetsi\backend
.venv\Scripts\activate
$env:PYTHONUTF8 = "1"
uvicorn app.main:app --reload
```

Wait until the log shows all three models are ready:

```
INFO:     app: ASR ready: freococo/freococo-myanmar_asr
INFO:     app: TTS ready: freococo/freococo-MyanmarTTS
INFO:     app: AI tutor ready: aisingapore/Qwen-SEA-LION-v4.5-27B-IT
```

```powershell
# Window 2: frontend (http://localhost:5173)
cd C:\Users\paing\Desktop\Projects\myetsi\frontend
npm run dev            # desktop
npm run dev:phone      # Android on the same Wi-Fi: open https://<PC-IP>:5173 and accept the certificate warning
```

Open **http://localhost:5173/learn**.

## 2. Automated tests (run before every commit)

```powershell
cd C:\Users\paing\Desktop\Projects\myetsi\backend
pytest                  # expect: 407 passed (includes the real ASR, TTS and e5 models)
ruff check .

cd ..\frontend
npm test                # expect: 180 passed (includes axe accessibility audits of every page)
npm run typecheck
npm run lint
npm run build
npm run test:e2e        # real Chromium, desktop + phone: expect 77 passed, 13 skipped (~2 min)
                        # first time only: npx playwright install chromium
```

The browser tests use a fake backend inside the browser, so no server needs to run and no AI
quota is used. They check axe (with colour contrast), reflow at 400% zoom, 200% zoom with
extra text spacing, tap-target sizes, visible keyboard focus, and keyboard-only journeys.
Report: `frontend/playwright-report/index.html`.

---

## Phase 3: AI tutor

| # | What to do | What should happen |
|---|---|---|
| 3.1 | Open `/learn`. | You hear "Connecting to the server…", then "Ask a question by voice or by typing." |
| 3.2 | Tab to **Choose a subject** and pick **Biology**. | The screen reader reads the selected option. Reload the page: Biology is still selected. |
| 3.3 | Turn **Speak answers aloud** off. Tab to **Question**, type `Photosynthesis ဆိုတာ ဘာလဲ`, press **Enter**. | You hear "The AI tutor is thinking…". After about 5 to 25 seconds the screen reader reads "AI tutor's answer: …". The question box is cleared. |
| 3.4 | Ask a follow-up: `ဒါက ဘာကြောင့် အရေးကြီးလဲ`. | The answer is still about photosynthesis, so context is kept. |
| 3.5 | Ask `ဇီဝဗေဒ ဖတ်စာအုပ် စာမျက်နှာ ၄၅ မှာ ဘာရေးထားလဲ`. | The tutor says it cannot see textbooks and **does not invent** page content. |
| 3.6 | Press **Alt+Shift+L**. | Focus moves to the latest answer, which you can read line by line. Each answer ends with "This answer is not checked against a textbook." |
| 3.7 | Ask 6 questions quickly. | The 6th gets "You are asking very quickly. Wait N seconds…" (limit: 5 per minute per student). |
| 3.8 | Stop the backend (Ctrl+C in window 1) and ask a question. | "Cannot reach the server…" or "The connection was lost…". The page does not break. Restart the backend: you hear "Connected again." |
| 3.9 | Press **New conversation**. | You hear "New conversation started." The list is empty and focus stays on the button. |
| 3.10 | Close the tab and open `/learn` again. | The conversation is gone (it is kept only while the tab is open). A plain reload keeps it. |

**Model quality (native speaker needed):**

```powershell
cd backend; .venv\Scripts\activate; $env:PYTHONUTF8 = "1"
python -m scripts.evaluate_llm      # about 3 minutes (SEA-LION allows 10 requests a minute)
```

Rate each answer in `backend/eval_results/llm_report.md` from 1 to 5.

## Phase 4: Burmese text-to-speech

| # | What to do | What should happen |
|---|---|---|
| 4.1 | Run `python -m scripts.evaluate_tts` in `backend/`. | WAV files and `tts_report.md` appear in `backend/eval_results/tts/`. **Listen** to each file and rate pronunciation, naturalness, speed and technical terms. Compare the `steps8` and `steps12` versions. |
| 4.2 | On `/learn`, keep **Speak answers aloud** on and ask a typed question. | You hear "Answer received. Playing it now." A few seconds later the **MyanmarTTS voice** reads the answer sentence by sentence. The screen reader does **not** read the whole text over the voice. |
| 4.3 | While it plays, press **Alt+Shift+P** (or **Pause**). | Playback pauses and you hear "Paused." The same button now says **Resume**, and focus stays on it. Press again to resume. |
| 4.4 | Press **Escape** (or **Stop**). | Playback stops and you hear "Stopped." The button now says **Play again**. |
| 4.5 | Press **Alt+Shift+A** (or **Play from start**). | The whole answer plays again from the beginning. |
| 4.6 | Ask `DNA နဲ့ RNA ဘာကွာလဲ`. | The voice says "ဒီအန်အေ" for DNA. English words in brackets are shown on screen but not spoken. |
| 4.7 | Set `TTS_ENGINE=none` in `.env` and restart the backend. | The **Speak answers aloud** note says spoken answers are unavailable. Answers are read by the screen reader instead, and nothing crashes. Set it back to `myanmartts` afterwards. |
| 4.8 | API check: open http://localhost:8000/docs, then `POST /api/speech/synthesize` with `{"text": "မင်္ဂလာပါ။"}`. | Returns a playable WAV (22.05 kHz). |

**Speed on your PC (measured):** each sentence takes about 5 to 10 seconds of CPU for 5 to 8 seconds of
audio. The first sentence plays about 4 seconds after the answer text arrives, and the rest
follow without gaps.

## Phase 5: Complete voice loop (MVP)

| # | What to do | What should happen |
|---|---|---|
| 5.1 | Press **Alt+Shift+R** (or **Record**). Say a question in Burmese, then **stay quiet for 2 seconds**. | Start beep, then you speak, then recording **stops by itself** with the stop beep. You hear "Recognizing your speech…", then "You said: …. Asking the tutor…", then "Answer received. Playing it now." Then you hear the spoken answer. You never pressed Send. |
| 5.2 | Ask a follow-up by voice. | The tutor answers in context. |
| 5.2b | Ask a voice question and mumble a word on purpose. | The answer starts with "သင်မေးတာက … ဖြစ်မယ် ထင်ပါတယ်" (the question as understood), so you can tell if you were misheard. Say random words: the tutor asks you to say it again instead of guessing. |
| 5.3 | While an answer is playing, press **Alt+Shift+R** and start a new question. | The answer stops immediately (interrupt) and the new question is recorded. |
| 5.4 | Ask a question, then press **Escape** while you hear "thinking". | "Question stopped." The server stops working on it. |
| 5.5 | Restart the backend while the page is open. | "The connection was lost… Reconnecting…", then "Connected again." Ask a follow-up: the earlier conversation is remembered (the browser re-sends it). |
| 5.6 | Do steps 5.1 to 5.4 with **NVDA on and the monitor off**, keyboard only. | Everything works without seeing the screen. |
| 5.7 | Android phone (`npm run dev:phone`): repeat 5.1 to 5.3 with TalkBack. | The microphone permission prompt appears only when you first press Record. The answer plays after the question. If the phone blocks automatic playback, you hear "Press Play" and the Play button works. |
| 5.8 | Say nothing for 60 seconds after pressing Record. | Recording does **not** stop for silence alone; it stops at the 60-second limit, with a "10 seconds left" warning first. |

## Phase 6: Textbook answers (RAG)

Setup (once): add the sample notes, or your own legally obtained textbook.

```powershell
cd backend
.venv\Scripts\activate
$env:PYTHONUTF8 = "1"
python -m scripts.textbooks add content\sample\biology_notes.md --grade 12 --subject biology --title "MyETSI နမူနာ ဇီဝဗေဒ မှတ်စု"
python -m scripts.textbooks add content\sample\chemistry_notes.md --grade 12 --subject chemistry --title "MyETSI နမူနာ ဓာတုဗေဒ မှတ်စု"
python -m scripts.textbooks list
# A real PDF (printed page = PDF page + offset):
python -m scripts.textbooks add content\biology12.pdf --grade 12 --subject biology --title "ဇီဝဗေဒ အတန်း ၁၂" --page-offset -4
```

| # | What to do | What should happen |
|---|---|---|
| 6.1 | Subject **Biology**, ask `အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းဆိုတာဘာလဲ`. | The answer explains photosynthesis and **ends with** "ဤအဖြေသည် MyETSI နမူနာ ဇီဝဗေဒ မှတ်စု၊ အခန်း ၂ …၊ စာမျက်နှာ ၃ … ကို အခြေခံထားပါသည်။". The voice reads it too. Under the answer: "This answer is based on the textbook." |
| 6.2 | Ask `စာမျက်နှာ ၂ မှာ ဘာရေးထားလဲ`. | It explains page 2 (mitosis and meiosis) and cites page 2. |
| 6.3 | Ask something the notes don't cover: `လူ့နှလုံးမှာ အခန်း ဘယ်နှခန်း ရှိလဲ`. | It answers carefully, then says "ဤအဖြေကို ဖတ်စာအုပ်ထဲတွင် ရှာမတွေ့သဖြင့် … မရှိပါ။". **No invented page numbers.** |
| 6.4 | Subject **Physics** (no textbook added), ask a question. | A normal answer with no textbook claim. The note under it says it is not checked against a textbook. |
| 6.5 | Ask a follow-up: `ဒါက ဘာကြောင့် အရေးကြီးလဲ`. | Still grounded in the photosynthesis pages (follow-ups are searched with the previous question). |
| 6.6 | Run `python -m scripts.textbooks add` on a **Zawgyi** text file. | Refused: "This document is Zawgyi-encoded. Convert it…". |
| 6.7 | Add the same file twice. | "Not added: This file has already been added." |
| 6.8 | While the server runs, add or delete a textbook. Wait 30 s. | `http://localhost:8000/api/ai/curriculum` shows the change, with no restart needed. |
| 6.9 | Write 20+ of your own questions with their correct page into a CSV (see `backend/eval_retrieval/sample_questions.csv`) and run `python -m scripts.evaluate_retrieval <csv>`. | Shows how often the right page is found. If "not found" questions still get passages, raise `RAG_MIN_SIMILARITY` slightly (e.g. 0.81). The tutor's own check catches most of these anyway. |

## Phase 7: Student accounts and learning history

Use **two browsers** (for example Chrome and a Firefox private window) for the two-student
checks. Use made-up usernames, never a real student's name.

| # | What to do | What should happen |
|---|---|---|
| 7.1 | Open `/` as a guest and Tab through the header. | After Home and Learn by voice come **Sign in** and **Create account**. |
| 7.2 | **Create account**: type username `ab`, any password, press **Create account**. | Focus moves to **Username** and the screen reader reads the error ("3 to 32 English letters…") with the field. |
| 7.3 | Try password `12345678`, then `aung_test` as username and password. | "Too easy to guess", then "must be different from the username", read on the **Password** field. |
| 7.4 | Create `test_student_1` with password `rain falls in june` and a Burmese name. Turn on **Show password** once to check it. | You land on the learning page, hear "Welcome, …. You are signed in." Under the intro: "Your questions and answers are saved… Voice recordings are never saved." The header now has **My history**, **Settings**, **Sign out**. |
| 7.5 | Ask two questions (one typed, one by voice). Open **My history**. | One conversation, titled with your first question. Its link is followed by "Biology. 2 questions. Last used …" (Burmese digits in Burmese). **Study sessions** shows one session with 2 questions. |
| 7.6 | Open the conversation. | Both questions and answers are there, with "based on the textbook" notes where they applied. |
| 7.7 | Press **Continue this conversation** and ask a follow-up. | The learning page shows the earlier questions. The tutor answers in context. In **My history** it is still **one** conversation, now with 3 questions. |
| 7.8 | Restart the backend, reload `/learn`. | Still signed in (the login lasts 30 days). |
| 7.9 | **Settings**: usual subject **Physics**, turn **sound cues** off, **Save settings**. | "Settings saved." Record: no beeps. Reload `/learn`: Physics is selected. |
| 7.10 | **Settings**: language **English**, Save. | The whole site switches to English and `<html lang>` is `en`. Switch back. |
| 7.11 | **Settings**: turn **Save my questions and answers** off, Save. Ask a question. | The learning page says "Saving your history is turned off." The question does not appear in My history. Turn it back on. |
| 7.12 | Delete a conversation: press **Delete**, then **Cancel**, then **Delete** and **Yes, delete**. | The question gets focus and is read. Cancel puts focus back on Delete and says nothing was deleted. Yes: "The conversation was deleted." and you are back on My history. |
| 7.13 | In browser B sign in as the same student. In browser A, **Change password**. | A: "Your password was changed…". B: the next page load shows you as signed out. Signing in with the old password fails. |
| 7.14 | Enter a wrong password 5 times on **Sign in**. | The 6th try says "Too many attempts. Please wait … seconds." Other students can still sign in. |
| 7.15 | Browser B: create `test_student_2`. Copy a conversation URL (`/history/<id>`) from student 1 into browser B. | "This conversation was not found." Student 2's history is empty. |
| 7.16 | **Sign out**. | "You have signed out." The header shows Sign in again. The learning page's conversation is cleared (shared computers). |
| 7.17 | **Settings → Delete account**: enter the password, **Delete my account**, **Yes, delete**. | "Your account was deleted." You are on Home as a guest and cannot sign in with that username any more. |
| 7.18 | Do 7.2 to 7.7 and 7.12 with **NVDA, monitor off**, and on Android with **TalkBack**. | Every field has its label and hint read. Errors are read when focus moves to them. Nothing needs a mouse. |
| 7.19 | Guest check: sign out and use `/learn`. | Works exactly as before. The note says the conversation is not saved, with a Sign in link. |

## Phase 8: Testing, accessibility and optimization

**Automated (section 2):** functional tests for every feature, axe audits, real-browser
accessibility checks, and stage timings on every question.

**Evaluation scripts** (in `backend/`, with `.venv` active and `$env:PYTHONUTF8 = "1"`):

| Script | What it measures | Needs |
|---|---|---|
| `python -m scripts.benchmark` (`--threads 2` = small server, `--llm` = also SEA-LION) | Time, CPU and memory per stage. Report: `eval_results/benchmark.md`. Summary: [PERFORMANCE.md](PERFORMANCE.md) | Models downloaded |
| `python -m scripts.evaluate_asr` | Recognition accuracy (SER/CER) on real voices, grouped by speaker, speed, noise, device | Consented clips in `eval_data/` |
| `python -m scripts.evaluate_asr_robustness` (`--noise-file classroom.wav`, `--synthetic`) | Accuracy with added noise (20/10/5 dB), faster/slower speech, quiet voice, phone audio | Clips, or `--synthetic` for a trend only |
| `python -m scripts.evaluate_burmese` (`--tts` for WAVs) | Answers to `eval_burmese/questions.csv` (terms, English terms, numbers, maths, long, colloquial, must-not-invent). Automatic Unicode/Zawgyi/markup/speech checks + a rating sheet | SEA-LION key (about 20 requests) |
| `python -m scripts.evaluate_tts` | Pronunciation of numbers, maths, acronyms, terms (listen) | Models |

**Manual checks:**

| # | What to do | What should happen |
|---|---|---|
| 8.1 | Record 10+ consented questions from 3+ speakers (different regions, fast and slow, a quiet and a noisy room, phone and laptop). Fill `eval_data/manifest.csv` and run `evaluate_asr` and `evaluate_asr_robustness`. | Note the SER per group. Compare with the synthetic trend below. |
| 8.2 | Rate `eval_results/burmese_report.md` (native speaker): correctness, clarity, natural Burmese. Listen to the `--tts` WAVs. | Scores for each category; list wrong or unnatural answers. |
| 8.3 | Browser zoom 200% and 400% (Ctrl +) on `/learn`, `/settings`, `/history`. | Nothing cut off, no sideways scrolling, focus ring visible. (Automated too; confirm by eye.) |
| 8.4 | Windows High Contrast (Settings, Accessibility, Contrast themes) on `/learn`. | Buttons, focus ring and the status box stay visible. |
| 8.5 | NVDA + Chrome and NVDA + Firefox, monitor off: steps 5.1-5.6 and 7.2-7.7. TalkBack + Chrome on Android: the same. | Every control named, every status change read, nothing needs sight. |
| 8.6 | Sessions with visually impaired students: [USER_TESTING.md](USER_TESTING.md). | Problems listed by severity; fix blockers and majors first. |
| 8.6b | On `/learn` choose **English** with "Speak answers aloud" on. | The screen reader announces the English tip. Press its button: spoken answers turn off, focus is on the checkbox, and the next answer is read by the screen reader, English words included. |
| 8.7 | On the laptop server (`scripts.serve`, Phase 9): watch the per-question `timings` log lines. | First sound and total times close to PERFORMANCE.md. |

**Results so far (2026-11-20):**
- Burmese answers (SEA-LION, 20 questions): 19 answered, 1 timed out (60 s). All 19 were Myanmar
  Unicode (NFC), no Zawgyi, no Markdown, complete sentences. Both "must not invent" questions
  were answered honestly. **4 of 19 contained English words the voice skips** (e.g. "slope",
  "intercept"; the English-grammar answer). Decided: option (c), see Known limitations.
- Recognition robustness (synthetic voice, trend only): clean 12% SER; added noise 23-28%;
  faster/slower speech, quiet voice and phone audio roughly unchanged. **Background noise is
  the main risk**: test with real noisy recordings.
- Performance and memory: [PERFORMANCE.md](PERFORMANCE.md). Peak memory cut from 1.34 GB to 1.06 GB.
- Fixed in Phase 8: checkboxes shrank to 13-21 px wide next to long labels (found by the
  tap-size browser test).

---

## Phase 9: Deployment (laptop + Cloudflare tunnel)

Setup and daily use: [DEPLOYMENT.md](DEPLOYMENT.md). Start with
`cd backend; .venv\Scripts\activate; python -m scripts.serve` and use the printed
**Students open** address.

| # | Do this | Expect |
|---|---|---|
| 9.1 | Run `python -m scripts.serve`. | Website build (if needed), "Database backed up to ...", models load, then "MyETSI is running" with a `https://....trycloudflare.com` address. |
| 9.2 | Open the address on an **Android phone** (mobile data, not the laptop's Wi-Fi). | Home page in Burmese, padlock (HTTPS). |
| 9.3 | On the phone, `/learn`: record a Burmese question (allow the microphone). | Transcript, answer, and the answer is **spoken** on the phone. |
| 9.4 | Same with **TalkBack** on. | Status announcements and the English tip (8.6b) work as on the laptop. |
| 9.5 | Create an account on the phone, ask a question, open My history. | The conversation is saved. Sign out works. |
| 9.6 | Ctrl+C in the server window. | Server and tunnel stop; the address stops working. Start again: a new address; the account still works there. |
| 9.7 | `python -m scripts.backup_db --list`. | One backup per start, newest 14 kept. |
| 9.8 | From another laptop on the same Wi-Fi, open `http://<this laptop's IP>:8000`. | Does not connect (the server listens on 127.0.0.1 only). |
| 9.9 | During a session, watch the server window. | One `turn timings` line per question, numbers only (no question text). |

**Results so far (2026-11-20, automated browser check through a real tunnel, desktop Chromium):**
site served with CSP and no console errors; WebSocket connected; a typed question was answered
with 38.5 s of speech (first sound 12.4 s); an account was created, read and deleted through the
tunnel (same-address origin rule, Secure httpOnly cookie); `/openapi.json` is hidden. Found and
fixed: the Content-Security-Policy blocked the silent `data:` WAV that unlocks audio on phones.
Not yet checked: a real phone on mobile data (9.2-9.5).

---

## Acceptance criteria status

Status as of 2026-11-19. ✅ = verified automatically or live. 👤 = needs your manual check.

**Phase 3: AI tutor**
- ✅ Students can submit Burmese questions (typed and voice). Tested live with SEA-LION.
- 👤 AI generates understandable Burmese answers. Needs native-speaker rating (`llm_report.md`).
- ✅ Answers reflect the selected grade and subject (system prompt). Live: the tutor stayed in Chemistry.
- ✅ Follow-up questions keep context. Tested live, both REST and WebSocket.
- ✅ Errors and unavailable model responses are handled, with Burmese messages for every error code.

**Phase 4: Text-to-speech**
- ✅ AI answers are converted into Burmese speech (MyanmarTTS, live).
- ✅ Audio can be played and repeated (Play again / Play from start).
- ✅ Students can pause and stop playback (buttons + Alt+Shift+P / Escape).
- 👤 Generated speech is understandable. Listen to `eval_results/tts/*.wav` and the live answers.
- ✅ TTS failures do not crash the session: the text stays and the student is told where to find it.

**Phase 5: Voice loop**
- ✅ Students can complete a conversation using voice (live: audio, transcript, answer, speech).
- ✅ Students can ask follow-up questions.
- ✅ Students can interrupt audio playback (new recording, Stop, Escape).
- ✅ Connection failures are handled gracefully (reconnect with back-off, history restored).
- 👤 The website remains usable without visual interaction. Steps 5.6 and 5.7 with NVDA and TalkBack.

**Phase 6: Textbooks (RAG)**
- ✅ Multiple grades and subjects supported (per grade+subject index; Grade 12, six subjects now).
- ✅ Relevant passages retrieved (sample notes: right page first 5 of 6, in top 4 for 6 of 6).
- ✅ Answers use the retrieved context (live: SEA-LION used pages 3 and 4 for photosynthesis).
- ✅ Sources are identified accurately (title, chapter and page from the database, never from the model).
- ✅ Missing information is handled honestly ("not found in the textbook"; no invented references).
- 👤 Real Grade 12 textbooks: add them and run 6.9 with your own questions.

**Phase 7: Accounts and history** (status as of 2026-11-20)
- ✅ Registration, login, logout (username + password; Argon2id; httpOnly cookie).
- ✅ Profile management: name, grade, usual subject, language. Grade is Grade 12 only for now.
- ✅ Conversation history saved automatically (WebSocket and REST), reviewable, continuable, deletable.
- ✅ Learning session history (subject, time, number of questions; only sessions with questions).
- ✅ Accessibility preferences: speak answers, sound cues, language. Applied on every device after sign-in.
- ✅ Authorization: every query is scoped to the signed-in student; another student's id gives 404 (automated tests).
- ✅ Input validation, rate limiting (logins, sign-ups, password checks), cross-site request protection (Origin check + SameSite).
- ✅ No raw voice recordings are stored (no column for them); "Save my history" can be turned off; history and account can be deleted.
- ⏸ Row Level Security: SQLite has none; authorization is enforced in the API. Not needed with the Phase 9 laptop decision (no Supabase); add RLS if MyETSI moves to Supabase.
- 👤 Steps 7.1 to 7.19, especially 7.18 with NVDA and TalkBack. Native-speaker review of the new Burmese strings.

**Phase 8: Testing, accessibility, optimization** (2026-11-20)
- ✅ 8.1 Functional: recording, recognition, AI answers, retrieval, synthesis, conversations and
  accounts have automated tests (backend 407, frontend 180, browser 77).
- ✅ 8.2 Keyboard-only journeys, 200%/400% zoom, phone and desktop sizes, contrast, tap sizes:
  automated in a real browser. 👤 NVDA and TalkBack (8.5).
- 🔶 8.3 Burmese: Unicode output, numbers, maths, terms, long questions checked on 20 live
  answers; noise/speed trend measured. 👤 Real accents and noisy recordings (8.1); native
  rating (8.2); pronunciation (evaluate_tts).
- ✅ 8.4 Upload size, ASR, LLM, TTS, total time, memory and CPU measured; memory reduced 21%.
  ✅ Measured on the laptop server through the tunnel (Phase 9, DEPLOYMENT.md).
- 👤 8.5 User testing with visually impaired students: kit ready (USER_TESTING.md).

**Phase 9: Deployment** (plan 9.1-9.4, adapted: laptop + Cloudflare tunnel, SQLite)
- ✅ One address serves the website, API and WebSocket over HTTPS (tested through a real tunnel).
- ✅ HTTPS, no keys in the frontend, protected WebSocket, request limits with real client IPs,
  security headers, API docs hidden, database backups. Resource use measured (DEPLOYMENT.md).
- 👤 Microphone and spoken answers on a real phone over the tunnel (9.2-9.5).
- ⏸ Cloudflare Pages, Supabase, pgvector, RLS: not used with the laptop decision.

## Known limitations

- **Speed:** a full answer takes about 8 to 25 seconds (SEA-LION) plus about 4 seconds to the first spoken sentence (CPU TTS).
- **SEA-LION free key:** 10 requests per minute shared by the whole app, and SEA-LION may use questions to improve
  its service. Only the question text, grade and subject are sent, never names.
- **TTS:** English words other than short acronyms are not spoken (they stay on screen). Letter
  names (DNA → ဒီအန်အေ) need native-speaker review.
- **Speech recognition:** the ASR model cannot output English words. Type such questions instead.
- **Accounts:** no email, so there is no "forgot password". A forgotten password currently means a new account (an admin reset is a possible later feature). Login limits are in memory, per server process.
- **Saved titles:** a conversation's title is its first question, so a misheard voice question gives a misheard title.
- **English words in spoken answers:** MyanmarTTS only speaks Myanmar script. Short acronyms are spelled (DNA), but longer English words are skipped, so a listener can miss key terms (4 of 19 test answers; English-subject answers especially). The text on screen and the screen reader still have them. Decided (option c): for the English subject the learning page tells students this and offers a button that turns spoken answers off so their screen reader reads the whole answer. Check with NVDA/TalkBack that the screen reader reads the English words correctly (8.5). Other subjects still lose longer English words in speech.
- **Noisy rooms:** recognition errors roughly double with background noise, and the hands-free stop (2 s of silence) may not trigger when the room is never quiet. The Stop button and the 60-second limit still work.
- **Hosting:** MyETSI runs on the laptop (no free cloud host fits ~1 GB; DEPLOYMENT.md). It is only available while the laptop is on and `scripts.serve` runs, and the address changes on every start. Traffic passes through Cloudflare.
- **Textbooks:** Zawgyi PDFs must be converted first. Scanned PDFs need Tesseract with Burmese data. Some PDFs extract Burmese text in the wrong order (font issues): check `textbooks add` output and a few answers.
- **Streaming:** whole recordings are transcribed after you stop. The model has no streaming
  mode (plan 5.4: partial transcription is not possible with this model).
