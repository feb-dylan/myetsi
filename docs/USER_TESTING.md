# MyETSI user testing kit (Phase 8.5)

Usability sessions with visually impaired students, led by a facilitator. Nothing extra is
stored in the app: the facilitator takes notes on paper or in this template.

**Plan rule:** prioritise what students say and do over visual design preferences.
**The Burmese text below needs a native speaker's review before use.**

---

## 1. Who and how many

- 5 students is enough to find most problems (more sessions after fixing them beats more
  students in one round). Mix: totally blind and low vision; NVDA and TalkBack users;
  Android phone and computer; different home regions (accents).
- Grade 11-12 (the content is Grade 12).
- Each student gets a code (P1, P2, ...). Never write names next to notes.

## 2. Ethics and consent

- Students under 18 need **a parent's or guardian's consent** as well as their own.
- Read the consent script aloud (blind participants cannot read a paper form). Record their
  spoken "yes" in the notes, or have a witness sign for them.
- Participation is voluntary; they may stop at any time without giving a reason.
- **No audio or video recording** unless they agree to it separately. By default only notes.
- Use made-up test accounts (`p1_test` ...), never real names. Delete the accounts and their
  history after the study (Settings, Delete account).
- Questions are sent to the SEA-LION AI service, and all traffic passes through Cloudflare
  (the tunnel that gives the site its HTTPS address): tell them not to say personal information.

### Consent script (read aloud)

**မြန်မာ**

> မင်္ဂလာပါ။ ကျွန်တော်/ကျွန်မတို့ဟာ မျက်မမြင်နဲ့ အမြင်အားနည်းတဲ့ ကျောင်းသားတွေ အသံနဲ့ လေ့လာနိုင်ဖို့
> MyETSI ဆိုတဲ့ ဝက်ဘ်ဆိုက်ကို စမ်းသပ်နေပါတယ်။ ဒီနေ့ စမ်းသပ်တာက ဝက်ဘ်ဆိုက်ကို ဖြစ်ပြီး သင့်ကို
> စစ်ဆေးတာ မဟုတ်ပါဘူး။ မှားတယ် ဆိုတာ မရှိပါဘူး။ ခက်ခဲတာ တွေ့ရင် အဲဒါက ကျွန်တော်တို့ ပြင်ရမယ့်
> အချက် ဖြစ်ပါတယ်။
>
> မိနစ် ၄၅ ခန့် ကြာပါမယ်။ လုပ်ဆောင်ချက် အချို့ကို လုပ်ခိုင်းပြီး လုပ်နေစဉ် စဉ်းစားနေတာတွေကို အသံထွက်
> ပြောပေးပါ။ ကျွန်တော်တို့က မှတ်စု ရေးပါမယ်။ သင့်နာမည်ကို မှတ်စုထဲ မရေးပါဘူး။ သင် သဘောမတူဘဲ
> အသံ (သို့) ဗီဒီယို မဖမ်းပါဘူး။
>
> မေးခွန်းတွေကို AI ဝန်ဆောင်မှုဆီ ပို့ပါတယ်။ မေးခွန်း၊ အသံနဲ့ အဖြေတွေဟာ Cloudflare ကွန်ရက်ကိုလည်း
> ဖြတ်သွားပါတယ်။ ဒါကြောင့် ကိုယ်ရေးကိုယ်တာ အချက်အလက် မပြောပါနဲ့။
> ဘယ်အချိန်မဆို အကြောင်းပြချက် မပေးဘဲ ရပ်နိုင်ပါတယ်။ ပါဝင်ဖို့ သဘောတူပါသလား။

**English**

> Hello. We are testing MyETSI, a website that lets blind and visually impaired students learn
> by voice. Today we are testing the website, not you. There are no wrong answers: if
> something is hard, that is something we need to fix.
>
> It takes about 45 minutes. We will ask you to do some tasks and to say aloud what you are
> thinking while you do them. We will take notes, without your name. We will not record audio
> or video unless you agree.
>
> Your questions are sent to an AI service, and questions, voice and answers also pass
> through Cloudflare's network, so please do not say personal information. You may
> stop at any time without giving a reason. Do you agree to take part?

## 3. Before the session (checklist)

- [ ] Consent (student, and guardian if under 18).
- [ ] The student's **own** device and screen reader if possible (their speed and voice settings).
      Note: device, browser, screen reader and version.
- [ ] App running: `python -m scripts.serve` (docs/DEPLOYMENT.md); the new address sent to the
      student's device; a test question works on that device.
- [ ] Textbooks added for at least one subject (Biology sample notes or a real textbook).
- [ ] Quiet room. Optionally one task repeated with normal background noise (classroom).
- [ ] Observation sheets printed or open (section 6). A second person to take notes helps.
- [ ] Facilitator does **not** point at the screen or touch the device unless asked.

## 4. Session plan (about 45 minutes)

| Time | Part |
|---|---|
| 5 min | Welcome, consent, how they usually study and use their phone/computer |
| 5 min | Warm-up: open the site on their device; facilitator only gives the address |
| 25 min | Tasks (section 5), think aloud |
| 8 min | Spoken questionnaire (section 7) |
| 2 min | Thanks; delete the test account together (or later) |

**Help levels** (write one per task): 0 = alone, 1 = a hint ("try the headings"),
2 = step-by-step help, 3 = facilitator did it / gave up.

## 5. Tasks

Read each task aloud. Do not name buttons or keys; let them find them.

| # | Task (say this) | Success when | Phase |
|---|---|---|---|
| T1 | "Find out what this website is and how to use it." | Explains in their words: ask by voice, hear an answer. | 1 |
| T2 | "Choose Biology and ask, by voice, what photosynthesis is." | Hears the spoken answer. | 2-5 |
| T3 | "Ask a follow-up question about it." | Answer stays on the topic. | 5 |
| T4 | "Stop the answer while it is playing, then hear it again from the start." | Stops and replays (button or shortcut). | 4 |
| T5 | "Ask a question that has an English word, for example DNA." | Types it (voice cannot do English) and hears the answer. | 3 |
| T6 | "Make your own account with the name p1_test." | Account created, they know they are signed in. | 7 |
| T7 | "Ask a question, then find it again in your history and continue that conversation." | Opens the saved conversation and asks again in it. | 7 |
| T8 | "Make the answers be read by your own screen reader instead of the app's voice." | Turns off "Speak answers aloud". | 4/7 |
| T9 | "Sign out." | Signed out, knows it. | 7 |
| T10 | (optional, noisy room) Repeat T2 with classroom noise. | Note recognition errors and whether recording stops by itself. | 8.3 |

Watch for: getting lost, waiting without knowing why, mishearing the MyanmarTTS voice,
the screen reader and the app's voice talking over each other, misrecognised questions,
answers that are too long or too hard.

## 6. Observation sheet (copy per participant)

Participant: P__ | Date: ____ | Device / browser / screen reader: ____________ | Low vision / blind

| Task | Help level 0-3 | Time | What happened (problems, errors) | Student's words |
|---|---|---|---|---|
| T1 | | | | |
| T2 | | | | |
| T3 | | | | |
| T4 | | | | |
| T5 | | | | |
| T6 | | | | |
| T7 | | | | |
| T8 | | | | |
| T9 | | | | |
| T10 | | | | |

Recognition: questions asked by voice ___, understood correctly ___.

## 7. Spoken questionnaire

Ask each question aloud; the answer is a number from 1 to 5 (1 = very bad / very hard,
5 = very good / very easy), then "why?". These are the plan's topics (section 8.5).

| # | မြန်မာ | English | 1-5 | Why |
|---|---|---|---|---|
| Q1 | ဝက်ဘ်ဆိုက်ထဲမှာ လိုချင်တဲ့ နေရာကို ရှာရ လွယ်ပါသလား။ | How easy was it to find your way around? | | |
| Q2 | အသံနဲ့ မေးခွန်းမေးတာ လွယ်ကူပါသလား။ | How easy was asking by voice? | | |
| Q3 | AI ဆရာရဲ့ အသံ (အသံထွက်) ကို နားလည်ရ လွယ်ပါသလား။ | How clear was the voice's pronunciation? | | |
| Q4 | အဖြေ ရဖို့ စောင့်ရတဲ့ အချိန် ဘယ်လိုလဲ။ | How acceptable was the waiting time for answers? | | |
| Q5 | ရှင်းပြချက်တွေ နားလည်ရ လွယ်ပြီး မှန်ကန်ပါသလား။ | How clear and correct were the explanations? | | |
| Q6 | စာလေ့လာဖို့ အသုံးဝင်ပါသလား။ | Overall, how useful is it for studying? | | |

Open questions:
- အခက်ခဲဆုံး ဘာလဲ။ / What was the hardest part?
- တစ်ခု ပြောင်းလို့ရရင် ဘာပြောင်းချင်လဲ။ / If you could change one thing, what would it be?
- စာမေးပွဲ အတွက် ဒါကို သုံးမလား။ ဘာကြောင့်လဲ။ / Would you use it to study for exams? Why?

## 8. After all sessions: results

1. Put every problem in one list with: task, how many students had it, help level, quote.
2. Rate severity: **Blocker** (could not finish a core task), **Major** (finished with help or
   much effort), **Minor** (annoying). Accessibility problems are never "minor" by default.
3. Fix blockers and majors first, then test again with new students.
4. Summarise the 1-5 scores per question (median and range, not just the average).
5. Delete the test accounts and any notes with identifying details when the study ends.

| Problem | Task | Students (of 5) | Severity | Fix idea |
|---|---|---|---|---|
| | | | | |
