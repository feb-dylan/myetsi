# MyETSI teammate setup — for the AI coding agent (OpenCode / Claude Code), with her human beside you

**Human reading this:** give this file to your coding agent and say *"Set up MyETSI
following TEAMMATE_SETUP.md."* You only do two things yourself, in Step 0:
get your own free AI key, and tell the agent when the models are downloading.
Everything else the agent does.

**Agent reading this:** follow the steps in order. Work on Windows PowerShell
(use `;` between commands, never `&&`). Repo: https://github.com/feb-dylan/myetsi
branch `feature/proposal-complete`. This is a Burmese education website for blind
students; accessibility rules are in `CLAUDE.md` — read it before changing any code.
Do not commit anything unless the human asks. Never print or commit API keys.

What you will end up with: the website running at a `https://…trycloudflare.com`
address (or `http://127.0.0.1:8000` locally), with 10 textbooks, their summaries and
476 quiz questions already prepared - no AI-quota time is spent regenerating them.

---

## Step 0 — Ask the human these two questions first

1. **API key (only secret needed):** MyETSI's tutor uses SEA-LION's free API
   (10 requests/minute, one trial key per person — *she must use her own key, not
   anyone else's*). Ask her to create a free account at
   https://playground.sea-lion.ai and copy the API key. She pastes it to you when
   you reach Step 4. Do not ask her to send it to anyone else, and never write it
   anywhere except `backend/.env` (Step 4).
2. **Space/time:** the AI models are ~1 GB to download once, and the laptop needs
   ~4 GB RAM free. First run takes 15–30 minutes mostly waiting for downloads.
   Confirm she is happy to leave the PC on during Step 5.

## Step 1 — Get the code and the data bundle

If she received `myetsi-teammate-bundle.zip` (from the project owner):

```powershell
Expand-Archive .\myetsi-teammate-bundle.zip -DestinationPath .
Move-Item .\myetsi-teammate-bundle\myetsi.db .\myetsi\backend\data\myetsi.db -Force
Move-Item .\myetsi-teammate-bundle\content\* .\myetsi\backend\content\ -Force
Move-Item .\myetsi-teammate-bundle\tessdata_best .\myetsi\backend\models\tessdata_best -Force
Move-Item .\myetsi-teammate-bundle\liblouis-3.40.0 .\myetsi\backend\models\liblouis-3.40.0 -Force
git clone https://github.com/feb-dylan/myetsi.git myetsi
cd myetsi; git checkout feature/proposal-complete
```

(order: unzip first, clone, then move the four items; create `backend\data` and
`backend\models` folders first if they don't exist.)

If there is no bundle, clone only — books/summaries/quizzes can be rebuilt later
with `python -m scripts.textbooks add …` + the Library page, but that takes
AI-quota time; the bundle exists to avoid that.

What's inside the bundle's database: 10 textbooks (Burmese + English Biology,
Chemistry, Physics, Mathematics, Myanmar, English Units 1–4), 518 text chunks with
embeddings, 161 summary parts, 476 quiz questions. **No user accounts, chat history,
or API keys are in it** — it was sanitized before zipping. She creates her own
account in the app (Step 8).

## Step 2 — Prerequisites

Install if missing (check with `python --version`, `node --version`, `git --version`):

- Git, Python 3.11+ (3.13 works), Node.js 20+ LTS (22 works)
- Optional, only for the public phone link: `winget install --id Cloudflare.cloudflared`
- Optional, only for photo OCR: Tesseract OCR engine (`winget install UB-Mannheim.TesseractOCR`)
  plus Burmese language data — the bundle's `tessdata_best` covers the data files;
  without the Tesseract program the photo feature simply reports unavailable.

## Step 3 — Install dependencies

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cd ..\frontend
npm install
cd ..
```

If PowerShell blocks `.venv\Scripts\Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or call
`.venv\Scripts\python.exe` directly instead of activating.

## Step 4 — Configure secrets (`.env`)

```powershell
Copy-Item backend\.env.example backend\.env
```

Edit `backend/.env` and set exactly one secret — the key from Step 0:

```
LLM_API_KEY=<her SEA-LION key>
```

Everything else in `.env.example` is already correct for local running. Leave
`SEALION_API_KEY=` etc. blank. **Never commit `.env`** (it is gitignored; verify
with `git status` that it does not appear).

## Step 5 — Download the AI models (~1 GB, once)

```powershell
cd backend
$env:PYTHONUTF8 = "1"
python -m scripts.download_models
```

Downloads Burmese speech recognition, MyanmarTTS, the multilingual-e5 embedding
model, English Whisper (base.en) and the Piper English voice into `backend/models/`.
Do **not** add `--all` (that pulls a 486 MB extra Whisper variant for evaluation).
If a download stalls, just run the same command again.

## Step 6 — First start and smoke test

Preferred (public link for phones, serves the built website + API + models):

```powershell
cd backend
python -m scripts.serve
```

It builds the frontend if needed, backs up the database, starts the server and a
Cloudflare quick tunnel, and prints an `https://….trycloudflare.com` address.
Give that address to the human. Ctrl+C stops everything.

Or development mode (two PowerShell windows):

```powershell
# window 1                          # window 2
cd backend; .venv\Scripts\Activate.ps1; $env:PYTHONUTF8="1"; cd frontend
uvicorn app.main:app --reload       npm run dev        # http://localhost:5173
```

Smoke test (agent: do this, don't just say "done"):

1. `Invoke-WebRequest http://127.0.0.1:8000/api/health` → expect 200.
2. Open the printed tunnel address (or http://localhost:5173) → home page loads.
3. Ask the tutor one question (Biology: "What is photosynthesis?" in English mode,
   or Burmese) → an answer arrives in ~7–30 s. SEA-LION free tier is 10/min total,
   so one test question is enough; do not spam it.
4. Run the automated suites and report the numbers:
   `cd backend; pytest -q` (expect ~490 passed) ·
   `cd frontend; npm test; npm run typecheck; npm run lint` (expect ~215 passed).

## Step 7 — Everyday use after setup

- Start: `cd backend; python -m scripts.serve` (same tunnel each time? No — the
  free tunnel address changes every start; the script prints the new one).
- It automatically backs up `backend/data/myetsi.db` to `backend/backups/`
  (newest 14 kept). Do not delete `backend/data/myetsi.db` — summaries, quizzes
  and book embeddings live there. Back it up before experimenting.
- Adding a textbook later: Library page (`/library`) works only for helper
  accounts: `cd backend; python -m scripts.helpers add <username>` (after she
  has registered that username in the app). Or CLI:
  `python -m scripts.textbooks add <file> --grade 12 --subject biology`.

## Step 8 — Her first account (human does this in the browser)

1. Open the site → **Create account** → username + password (8+ characters, any
   script). No email is asked or stored.
2. She is signed in immediately. Guest mode also works — signing in only adds
   saved history, settings sync and quiz-progress saving.
3. Full self-test script as a blind student: `docs/BLIND_STUDENT_TEST_GUIDE.md`.

## Troubleshooting (agent: check these before guessing)

| Symptom | Fix |
|---|---|
| `UnicodeEncodeError` with Burmese in logs | Set `$env:PYTHONUTF8 = "1"` in that PowerShell window. |
| `ModuleNotFoundError` in backend | You are not in `backend\` with `.venv` activated. Use `.venv\Scripts\python.exe -m …`. |
| Frontend blank / API 404s in dev | Backend must be running on port 8000; Vite proxies `/api` to it. |
| "AI tutor is not available" | `LLM_API_KEY` missing/wrong in `backend\.env`. Check the log line at startup: it prints `AI tutor ready: …` or a warning. |
| Burmese voice silent after a while | Known quota behaviour: 60 syntheses/min per client. Wait ~1 minute; repeated phrases are cached on the server. Screen-reader users can turn guidance off in the footer. |
| Port 5174/8000 already in use | Close the other dev server (`npm run dev` uses 5173; bottom of an old `scripts.serve` may still hold 8000). |
| Tunnel address won't load | Wait ~10 s after the script prints it (DNS propagation); the script already waits for it to answer. |
| Windows Firewall / SmartScreen warnings for downloaded models | Models are data files from Hugging Face repos pinned in `scripts/download_models.py`; tell the human what they are before proceeding. |

## Hard rules for the agent

- Never print, commit, or send the API key anywhere. It lives only in `backend/.env`.
- Never commit `backend/data/`, `backend/content/` book files, `backend/models/`,
  or the teammate bundle — they are gitignored on purpose (privacy + copyright).
- Never delete or overwrite `backend/data/myetsi.db` without a backup first
  (`python -m scripts.backup_db`).
- Budget the SEA-LION free quota (10 requests/min, shared by everyone using the
  demo): smoke tests = one question. Summaries/quizzes for the bundled books are
  already generated — do not regenerate them.
- Missing feature ≠ broken install: English voice, photo OCR and the public
  tunnel degrade gracefully when their optional pieces are absent; say so
  plainly instead of hacking around them.
