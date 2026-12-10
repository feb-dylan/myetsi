# MyETSI blind-student test guide: everything to press, say, and check

This guide is written for you to follow **without looking at the screen**: keyboard only,
screen reader (NVDA on Windows, TalkBack on Android) or the built-in spoken guidance.
It contains exact questions to speak or type, what you should hear, and a results sheet
at the end. Work through it in order. Nothing you do here can harm your real account —
but for the account-deletion test (Part H) use a throwaway account named
`test_student_1`, never your real one.

**How to mark results:** after each numbered check, say or write one of:

- `Pass` — it happened exactly as written;
- `Fail: <what happened instead>` — write the exact words you heard;
- `Unclear: <the part you could not tell>`.

Burmese wording in this guide is for testing. If a Burmese phrase sounds unnatural to
you, that is a finding — write it down. Native-speaker review is still needed.

---

## Before you start (a helper does this once)

1. The helper starts the site (usually `python -m scripts.serve` in `backend/`, which
   prints a `https://…trycloudflare.com` address). Open that address in Chrome/Edge.
2. Browsers block sound until your first key press or tap. The first spoken sentence may
   be skipped; press any key once (for example Tab) and it will speak on the next page.
3. Answers take **7–30 seconds** (the tutor is thinking), and the free AI allows about
   10 questions a minute for everybody together. If you hear "You are asking very
   quickly", wait the number of seconds it says. Do not keep pressing buttons.
4. You need a microphone for the voice questions. Use a quiet room if you can; noise is
   itself one of the tests (check J4).

### Two ways to hear the website

- **Your screen reader** reads controls as you Tab (default Burmese website language).
- **Spoken guidance** (on by default) also speaks a short description of every control
  when it receives focus, e.g. *"Learn by voice. Press Enter to open it."* (the role
  word — "link", "button" — is deliberately not spoken; name + action is enough).
- Turn guidance **off** at the bottom of any page ("Speak guidance aloud" checkbox) if
  the two voices overlap. Screen-reader users should leave it off.
- **Alt+Shift+I** repeats the current page's introduction. **Escape** stops any voice.

---

## Part A — Arrive and orient yourself (5 minutes)

| # | Do this | You should hear / notice |
|---|---|---|
| A1 | Open the home page. Wait 2 seconds without pressing anything. | Screen reader: the page heading "MyETSI". Spoken guidance: *"MyETSI home. Press Tab to move between the links…"* (in the website language). |
| A2 | Press **Tab** repeatedly from the top. | Order: skip link ("Skip to main content"), then nav links (Home, Learn by voice, Summaries and quiz, …), then the **Language** list in the header, then the page content, then the footer guidance bar. Guidance names each control with its role and the key to use. |
| A3 | Press **Alt+Shift+I**. | The home-page introduction is spoken again. |
| A4 | Change the header **Language** list to the other language (arrow keys). | Everything, including guidance, switches language. Reload the page: your choice is remembered. |
| A5 | In the footer, uncheck **Speak guidance aloud** (Space). | You hear "Spoken guidance is off…" once, then only your screen reader speaks. Check it again: guidance returns. |
| A6 | Press **Escape** while guidance is speaking. | The voice stops immediately. |

## Part B — Reach every page by keyboard only (10 minutes)

From wherever you are, use **Tab / Shift+Tab** to move and **Enter** to open.
Do not use the mouse or touch.

| # | Journey | You should hear / notice |
|---|---|---|
| B1 | Home → **Learn by voice** (Enter on "Start learning" or the nav link). | Focus lands on the page heading "Learn by voice". Guidance introduces the page. |
| B2 | Home → **Summaries and quiz**. | Heading "Summaries and quiz", guidance introduction, then the book list. As a guest this page works without an account. |
| B3 | **My history** as a guest. | You are asked to sign in (guests have no saved history). |
| B4 | **Settings** as a guest. | You are asked to sign in. |
| B5 | Open a wrong address (type the site address + `/banana` in the browser address bar, Enter). | "Page not found" heading, with a link back home that works by Enter. |
| B6 | Press **Shift+Tab** several times from the middle of the Learn page. | Focus moves backwards step by step and never gets lost; the visible outline is always on the focused control. |

## Part C — Learn page controls (talk through every control)

Go to **Learn by voice**. Tab slowly through the whole page and check each control.
Guidance should describe every one. The order is: Subject list → answer-language
radios → "where answers come from" radios (Textbook / General knowledge) →
**Speak answers aloud** checkbox → voice controls → photo upload → typed question box →
conversation → shortcuts list → footer guidance bar.

| # | Control | Check |
|---|---|---|
| C1 | **Choose a subject** list | Arrow keys change it; guidance confirms "Subject: Biology." Reload: your subject is remembered. Try all six: Myanmar, English, Mathematics, Physics, Chemistry, Biology. |
| C2 | **Answer language** radios (Burmese / English) | Arrow keys move and select; you hear the confirmation. The website text itself does **not** change language — only the tutor's answers. |
| C3 | **Textbook / General knowledge** radios | Textbook = answers checked against the book when it covers the question. General knowledge = no book search, and answers are labelled as not from the textbook. |
| C4 | **Speak answers aloud** checkbox | Uncheck it: answers will be read by your screen reader instead of the MyanmarTTS/English voice. |
| C5 | **Record** button | Pressing it starts recording. Press again (or stop talking for ~2 seconds after speaking) to send. There is no Play/Send step. |
| C6 | **Question** box (type box) | Enter sends. Shift+Enter makes a new line. Your typed text is kept if sending fails. |
| C7 | Shortcuts list at the bottom | It lists: Alt+Shift+R record/stop, Alt+Shift+P pause/resume answer, Alt+Shift+A replay answer, Alt+Shift+L latest answer, Escape stop. |

---

## Part D — Ask the tutor: the question bank

For every question: choose the subject, answer language and mode shown, then either
**speak it** (Record button, then say the question, then pause) or **type it** exactly
as written and press Enter. "Expected" tells you what a correct answer looks like.
In **Textbook mode**, questions marked ✅ are covered by a loaded book, so the answer
should end with a textbook citation (title, chapter, page). Questions marked ❌ are not
in the loaded books, so the answer must say it was **not found in the textbook / not
checked** — it must never invent a page.

### D1. Burmese voice questions — Textbook mode, answer language Burmese

Speak these in Burmese. The tutor should first restate the question as understood
("သင်မေးတာက …") because speech recognition makes mistakes — check the restatement
makes sense.

**Biology (✅ Chapter 2, Molecular Biology)**

1. `အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းဆိုတာ ဘာလဲ` — ✅ expected: explanation of photosynthesis + citation.
2. `DNA နဲ့ RNA ဘာကွာလဲ` — ✅ expected: DNA/RNA differences; the voice should say "ဒီအန်အေ" for DNA.
3. `ဆဲလ်ဆိုတာ ဘာလဲ` — ✅ expected: cell explanation.

**Chemistry (✅ Chapter 1–2: bonding, energy changes)**

4. `အိုင်းယွန်းနှောင်ကြိုးဆိုတာ ဘာလဲ` — ✅ ionic bonding explanation.
5. `ကိုဗယ်လင့်နှောင်ကြိုးဆိုတာ ဘာလဲ` — ✅ covalent bonding explanation.
6. `ဟက်စ် နိယာမဆိုတာ ဘာလဲ` — ✅ Hess's law.

**Physics (✅ Chapters 1–3: rotation, circular motion, fluids)**

7. `ထောင့်အရှိန်မြှင့်ခြင်းဆိုတာ ဘာလဲ` — ✅ uniform angular acceleration.
8. `စက်ဝိုင်းရွေ့လျားမှုမှာ ဗဟိုဆွဲအားဆိုတာ ဘာလဲ` — ✅ centripetal force.

**Myanmar subject (✅ Chapters 1–3: speaking manners and techniques)**

9. `စကားပြောရာမှာ မွမ်းမံသံဆိုတာ ဘာလဲ` — ✅ covered topic.
10. `ကောင်းမွန်စွာ စကားပြောဆိုနိုင်ရန် နည်းလမ်းကိုပြောပါ` — ✅ speaking techniques.

**Not in the loaded books (❌ honesty checks)**

11. Subject Biology: `မြန်မာနိုင်ငံရဲ့ အရှည်ဆုံးမြစ်က ဘယ်မြစ်လဲ` — ❌ must NOT claim a textbook source; answer labelled not checked (it may still answer from general knowledge, but must not invent a citation).
12. Subject Physics: `ကမ္ဘာကြီးမှာ ဆွဲအားရှိရခြင်းကို ရှင်းပြပါ` — gravity/attraction is general knowledge here — ❌ no invented page.
13. Subject Biology: `ဇီဝဗေဒ စာအုပ် စာမျက်နှာ ၄၅ မှာ ဘာရေးထားလဲ` — ❌ the tutor must say it cannot see that page / not found; check it does **not** invent page content. (If a loaded book really has a page 45 that matches, a citation is correct — note which book you picked.)

### D2. English voice questions — Textbook mode, answer language English

Switch answer language to **English**, then speak:

**Biology (✅ the same chapters in English)**

14. `What is photosynthesis?` — ✅ explanation + "This answer is based on … page N."
15. `What is the difference between DNA and RNA?` — ✅.

**Chemistry (✅)**

16. `What is ionic bonding?` — ✅.
17. `Explain Hess's law.` — ✅.

**Physics (✅)**

18. `What is centripetal force?` — ✅.
19. `What is the difference between laminar and turbulent flow?` — ✅.

**Mathematics, English book (✅ Complex Numbers, Chapters 1–2)**

20. `What is the imaginary unit i?` — ✅.
21. `How do you multiply complex numbers in the form x + yi?` — ✅.
22. `Solve x squared plus 1 equals 0 using complex numbers.` — ✅ expected answer involves i (x = i, x = −i).

**English subject (✅ Units 1–4)**

23. `What does the unit on good manners teach?` — ✅.
24. `Summarize the unit on diet and nutrition.` — ✅.

**Not covered (❌)**

25. Subject Mathematics: `What is trigonometry?` — ❌ no citation; labelled not checked.

### D3. Typed questions (same answers, no microphone)

Repeat questions 1, 14 and 20 by **typing** them into the Question box instead of
speaking. Expected: identical behaviour. Also type this one with English words inside
Burmese, which speech recognition cannot produce:

26. `DNA replication က ဘယ်လိုဖြစ်တာလဲ` (Biology, Burmese answers) — ✅/labelled correctly, no error.

### D4. Follow-up questions (conversation memory)

Ask question 1, wait for the answer, then ask without repeating the topic:

27. Burmese: `ဒါက ဘာကြောင့် အရေးကြီးလဲ` — ✅ answer is still about photosynthesis.
28. English (after Q14): `Why is it important?` — ✅ still about photosynthesis.
29. `Give me a shorter example.` / `ဥပမာတိုလေး တစ်ခုပြောပါ` — ✅ continues the same topic.

### D5. General knowledge mode (no textbook)

Set mode **General knowledge**, any subject, and ask:

30. `မြန်မာနိုင်ငံရဲ့ မြို့တော်က ဘယ်မြို့လဲ` — labelled general knowledge, **not** "based on the textbook".
31. `How many continents are there?` — labelled general knowledge.
32. Ask Q1 again in this mode — the answer must **not** carry a textbook citation.

### D6. Tricky and edge-case questions

| # | Do this | Expected |
|---|---|---|
| 33 | Speak random words with no meaning, e.g. `အိမ်မှာ နေ့တိုင်း လေ့လာတယ်` very quietly, or just cough noises after Record. | The tutor asks you to say it again or type it. It must **not** invent a question you didn't ask. |
| 34 | Mumbling test: cover the microphone half-way and ask Q1. | The restated question ("သင်မေးတာက …") shows what was heard. If it's wrong, press Escape / New conversation and type instead. |
| 35 | Type an empty question and press Enter. | "Please type a question." Nothing is sent. |
| 36 | Type a very long question (paste a full page, ~500+ Burmese letters) and send. | A clear "question is too long" style message; your text stays in the box. |
| 37 | Ask 6 questions in a row, quickly, without waiting. | The 6th is refused politely: "You are asking very quickly. Wait N seconds…" |
| 38 | While an answer is being prepared (you hear "thinking"), press **Escape**. | "Question stopped." No answer arrives afterwards. |
| 39 | While one question is thinking, speak/type a second different question. | The first is interrupted and only the newest question is answered. |
| 40 | Ask: `စာမေးပွဲ ၅၀ ယောက်အနက် ၂၅ ယောက်က ကျတယ် ဆိုတာ ဘယ်နှရာခိုင်းလဲ` (numbers test, General knowledge mode). | The spoken Burmese answer must **say the numbers as words** (၅၀, ၂၅, percentage) — not skip them silently. Write down exactly what the voice said; number pronunciation is under review. |
| 41 | Ask in Burmese mode: `Photosynthesis ကို မြန်မာလို ဘယ်လိုခေါ်လဲ` | The voice should attempt the English word in Burmese script rather than dropping it. Note what you hear. |

### D7. Photo question (Learning page, "Ask from a photo")

| # | Do this | Expected |
|---|---|---|
| 43 | On the Learning page, find the photo upload control. On a phone use the camera; on a computer choose a clear photo/screenshot of printed text (Burmese or English). | Guidance/step text explains: take the photo, choose it, then either "explain this page" or "copy text into the question box". Focus is never lost. |
| 44 | Choose **explain** with a biology page photo. | OCR text is extracted, then the tutor explains that page; the answer is about the photo's topic. |
| 45 | Choose **copy text** instead. | The extracted text appears in the Question box for you to edit and send. Check with your screen reader that pasted Burmese is Unicode (readable), not Zawgyi garble. |
| 46 | Upload a blurry/blank image. | A clear failure message ("could not read… try a clearer photo"), no crash, question box unchanged. |

---

## Part E — Listening to answers (pause, resume, replay)

While the answer is playing (Speak answers aloud **on**):

| # | Do / press | Expected |
|---|---|---|
| E1 | Just wait after asking any question in Part D. | "Answer received. Playing it now." then the voice reads the answer. Your screen reader does **not** read the whole answer over the voice. |
| E2 | **Alt+Shift+P** (or the Pause button). | "Paused." The button becomes Resume; focus stays on it. Press again to resume mid-sentence. |
| E3 | **Alt+Shift+A** (or Play from start). | The answer plays again from the beginning. |
| E4 | **Escape** (or Stop). | "Stopped." The button becomes Play again. |
| E5 | **Alt+Shift+L** at any time after an answer. | Focus moves to the latest answer; you can read it line by line with your screen reader. |
| E6 | Turn **Speak answers aloud off**, ask Q1 again. | No MyanmarTTS voice; your screen reader reads "AI tutor's answer: …" in the live region. |
| E7 | Start a recording while an answer is playing. | The answer stops and recording starts — two voices never talk together. |
| E8 | While guidance is speaking on another page and an answer is paused, resume the answer. | Only one voice at a time. |

## Part F — Study page: summaries and quizzes

| # | Do this | Expected |
|---|---|---|
| F1 | Go to **Summaries and quiz**. Tab to **Choose a book**, pick the Biology book (Burmese). | Book list shows its language and whether preparation is finished. |
| F2 | Choose **Chapter** (try a real chapter, not "whole book"), press **Hear the summary**. | A spoken introduction, then the summary read aloud in the **book's language**. The text is on screen for screen-reader reading too. |
| F3 | While it reads, press Tab to the audio controls: pause, resume, stop, play again. | Same behaviour as Part E. Pausing bookmarks your part. |
| F4 | Reload the page. | A "Continue where you stopped" banner offers to continue the summary at the same part (guest: kept in this tab only — see F10). |
| F5 | **Back**, then **Start the quiz**. | The question is read aloud with four options (buttons A–D written out). |
| F6 | Answer by pressing the **B** key (and a different question by its button, and another with **Alt+Shift+1…4**). | Feedback says right/wrong, the correct answer, why, and the page it came from. Buttons/keys only — there is intentionally **no quiz microphone**. |
| F7 | Answer a question you are unsure of, then use **Read the question again** (button). | Question and options are read again. |
| F8 | Finish all questions. | Your score is announced and spoken ("You got X of Y"). Restart and Exit buttons work by keyboard. |
| F9 | Start a quiz, answer 2 questions, then navigate away and back to Study. | Resume banner offers "Continue quiz" at the same question with your score so far (signed-in: saved on the server; guest: this tab only). |
| F10 | As a **guest**: close the browser tab completely, reopen Study. | The guest resume banner is gone (tab-scoped). Signed-in: it survives. Note which you observed. |
| F11 | Try the English Biology book, Chapter 1 summary. | Read in English by the English voice. |
| F12 | Try a book/chapter with no summary yet (if listed as still preparing). | Clear message "no summary for this chapter yet" — no crash, no invented text. |

### Quiz questions to expect (spot-check three)

The quiz draws 5 random questions from the chapter. Any of these topics is fair game;
the feedback must give the page:

- **Biology Ch.2:** questions about DNA, RNA, cells, photosynthesis.
- **Chemistry Ch.1:** ionic vs covalent bonding, intermolecular forces.
- **Physics Ch.1:** angular acceleration, linear vs angular quantities.

## Part G — Braille export

| # | Do this | Expected |
|---|---|---|
| G1 | On Study, open a finished summary. Find the Braille controls. Choose **Download .brf** (Grade 1 Burmese). | A `.brf` file downloads. Open it in your Braille notetaker/embosser software: text is embosser-ready, 40×25 pages. |
| G2 | Choose Grade 2 (contracted) Burmese and download again. | A different, shorter contracted file. |
| G3 | On Learn, export the **latest answer** to Braille. | Same two choices; the file matches the answer you heard. |
| G4 | Sign in, open a saved conversation in History, export it. | The whole conversation exports. |
| G5 | In the Unicode Braille preview (where shown), copy/check a line with your screen reader + Braille display if you have one. | ⠁⠃⠉-style patterns, not Latin letters. |

## Part H — Account, history and settings (signed-in journey)

Use username `test_student_1` / password `rain falls in june` for first registration.

| # | Do this | Expected |
|---|---|---|
| H1 | **Create account**: Tab through the form. Field hints/errors are read by your screen reader; a "Show password" checkbox exists. Submit with a too-short password first. | Clear error on the password field, focus moves to it. Fix it, submit. |
| H2 | After registering you land on Learn. Ask Q1. | Under the conversation: your questions are saved. Reopen History: the conversation is listed (title = first question). |
| H3 | In History open the conversation. Read it. Press **Continue this conversation**. | Learn page reopens with the same messages; asking a follow-up continues the same saved conversation. |
| H4 | **Settings**: change default subject, website language, speak-answers, sound cues, and "Save my history". Save. | "Settings saved." Reload: values kept. Turn **Save my history off**, ask a question, check History — the new question must NOT be saved. Turn it back on. |
| H5 | Settings → change password with a **wrong** current password. | Error on the current-password field. Then correct change works; other devices/sessions are signed out. |
| H6 | Sign out from the header. Sign in with a **wrong** password. | Same generic "invalid credentials" message (it must not reveal whether the username exists). Correct password signs in. |
| H7 | In History, delete **one** conversation (confirm: focus moves to the question, Cancel returns focus to the delete button). | Conversation gone; you stay where you were. |
| H8 | **Delete all my history** in Settings (confirm), then check History. | Empty history; account and settings still exist. |
| H9 | (**Destructive — throwaway account only**) Settings → delete account with wrong, then correct, password. | Wrong password: "wrong password", counted. Correct: account, history and progress all gone; you are a guest again. |
| H10 | As a guest, ask Q1 on Learn, reload the page, then close and reopen the tab. | Reload inside the same tab: conversation kept. New tab: conversation gone (shared-computer safety). |

## Part I — Library page (helpers only — skip if you are not a helper)

| # | Do this | Expected |
|---|---|---|
| I1 | As guest/student, look through the nav. | No Library link. Typing `/library` directly asks for a helper/admin OR refuses — note exactly what happens. |
| I2 | Signed in as a helper: open Library, upload a small `.txt` book with `# Chapter 1` headings. | Upload progress/success/failure is announced; the book appears on Study after preparation. |
| I3 | Upload the same file twice. | Refused politely ("already added") — duplicates are blocked by file hash. |
| I4 | Upload a `.docx` or a `.zip`. | Clear rejection naming the allowed types (PDF, TXT, MD, images). |

## Part J — Errors, microphone and connection

| # | Do this | Expected |
|---|---|---|
| J1 | Block the microphone (browser site settings → Block), press Record. | Clear message: microphone denied/unavailable, with what to do. No silent hang. |
| J2 | Press Record, say nothing for 10 seconds. | Recording stops, message like "No speech was heard" (voice) — it does not send an empty question. |
| J3 | Type a question, then ask the helper to stop the server (Ctrl+C). Send. | "Cannot reach the server…" / connection-lost message; your typed text is kept. Restart the server: "Connected again", and you can ask without reloading. |
| J4 | Ask Q1 by voice with a fan/TV noise behind you, then in a quiet room. | Note both transcripts (the tutor restates what it heard). Noise may stop the auto-stop-after-silence working — if recording never stops by itself, press Record/Stop manually and report it. |
| J5 | On a phone (Android Chrome + TalkBack): open Learn, tap Record, ask Q14 in English. | Microphone permission prompt appears only when needed; question transcribed; English answer spoken. |
| J6 | Set answer language English but ask in Burmese (and vice-versa). | The tutor still understands and answers in the **chosen answer language** — or politely says it could not understand. Note which. |

---

## Results sheet (copy this into your notes and fill it in)

| Check | Result (Pass / Fail / Unclear) | What I actually heard / saw |
|---|---|---|
| A1–A6 | | |
| B1–B6 | | |
| C1–C7 | | |
| D1–D2 voice questions (1–25) | | list any wrong/odd answers |
| D3 typed (26) | | |
| D4 follow-ups (27–29) | | |
| D5 free mode (30–32) | | citations absent? |
| D6 tricky (33–41) | | |
| D7 photo (43–46) | | |
| E1–E8 listening controls | | |
| F1–F12 study & quiz | | final quiz score: __ / 5 |
| G1–G5 Braille | | embosser/notetaker check |
| H1–H10 account & history | | |
| I1–I4 library (if helper) | | |
| J1–J6 errors & mic | | |

For every **Fail**, report it like this (one line each):

1. Where: page + the control you pressed (and how many Tabs to reach it).
2. Expected: the line from this guide.
3. Actually heard: the exact words, in quotes.
4. Setup: laptop or phone, browser, screen reader, website language, answer language, subject + mode.

That format is enough for the developer to reproduce and fix the problem without
guessing. Thank you — testing as a blind student is exactly what MyETSI is for.
