# MyETSI deployment (Phase 9)

How to run MyETSI so students can use it from their own phones and computers.

## What runs where

```
Student's phone / computer
        |  https://<random-name>.trycloudflare.com   (HTTPS: the microphone works)
        v
Cloudflare quick tunnel (free, no account)
        |  outgoing connection from the laptop; no router or firewall changes
        v
This laptop: cloudflared  ->  MyETSI server on 127.0.0.1:8000
                                - website (frontend/dist)
                                - API + WebSocket
                                - speech recognition, MyanmarTTS, textbook search (CPU)
                                - SQLite database (backend/data/myetsi.db) + backups
                                        |
                                        v
                               SEA-LION API (the AI tutor, over the internet)
```

### Why the laptop (decided 2026-11-20)

The server needs about 1 GB of memory with all local models (PERFORMANCE.md). Checked on
2026-11-20:

| Option | Result |
|---|---|
| Render Free | 512 MB: too small. |
| Hugging Face Spaces | Free CPU Basic has 2 vCPU / 16 GB, but the official docs now say Docker and Gradio Spaces "require a paid plan to create" (PRO). Only static Spaces are free. |
| Laptop + Cloudflare quick tunnel | Free, no account, HTTPS. **Chosen.** |

One address serves both the website and the API, so the login cookie works without
cross-site settings. The plan's Cloudflare Pages + Supabase setup is **not used** for now
(decision: SQLite on the laptop with backups). Revisit if a server with at least 2 GB of RAM
becomes available: then the same `scripts.serve` settings apply on that server.

## One-time setup (this laptop)

1. Backend: `cd backend`, `python -m venv .venv`, `.venv\Scripts\activate`,
   `pip install -r requirements.txt`, `python -m scripts.download_models`.
2. `backend\.env` with `LLM_API_KEY=...` (copy `.env.example`). Keep development values for
   the rest: `scripts.serve` switches to production settings by itself.
3. Frontend: `cd frontend`, `npm install` (the build happens automatically when needed).
4. Cloudflare tunnel program (free, open source):
   `winget install --id Cloudflare.cloudflared` (tested: version 2026.11.1).
5. Optional: textbooks (`python -m scripts.textbooks add ...`).

## Each session

```powershell
cd backend
.venv\Scripts\activate
python -m scripts.serve
```

It builds the website if frontend files changed, backs up the database, loads the models
(about a minute), opens the tunnel and waits until the address really works. Then it prints:

```
MyETSI is running.
  Students open:  https://sixth-bands-hugh-under.trycloudflare.com
  On this laptop: http://127.0.0.1:8000
```

- Share the **Students open** address (Viber/Telegram/SMS). A screen-reader user can open a
  link from a message more easily than typing a long address. **The address changes on
  every start**, so share it again each time.
- Keep the window open and the laptop **plugged in and on**. The script stops Windows from
  sleeping while it runs, but closing the lid may still sleep: set "When I close the lid: Do
  nothing" (plugged in) in Windows power settings for sessions.
- **Ctrl+C** stops the server and the tunnel. Students then see a Cloudflare error page (in
  English): tell them in advance when the service is available.

Other options: `--local` (no tunnel, this laptop only), `--build` (force a website rebuild),
`--threads 1` (even lighter), `--no-backup`, `--port 8001`.

## Light settings (the laptop is not powerful)

`scripts.serve` runs the server with:

- 2 CPU threads for the speech models and embeddings (`ASR_NUM_THREADS`, `TTS_NUM_THREADS`,
  `OMP_NUM_THREADS`), so the rest of the laptop stays usable;
- one process, no auto-reload, no per-request access log;
- one speech synthesis and one transcription at a time (existing defaults);
- no GPU (CPU-only PyTorch build).

Measured on this laptop through the tunnel (2026-11-20, 2 threads):

| | Value |
|---|---|
| Server memory | peak 877 MB while answering, about 400 MB idle; cloudflared 41 MB |
| CPU when nobody is asking | 0.5% of one core |
| Typed question to first sound | 12.4 s (AI tutor 6.9 s + first sentence 5.5 s) |
| 38.5 s spoken answer generated in | 23-29 s (faster than it plays, so no gaps) |

Busy times: the AI service allows 10 questions per minute for the whole app, and only one
answer is spoken (synthesised) at a time, so with several students asking at once, later
answers wait. That is fine for a class session with a few students, not for a whole school.

## Security and privacy

- The server listens on **127.0.0.1 only**: other devices on the Wi-Fi cannot reach it
  directly; everyone comes through the tunnel's HTTPS address.
- Client IPs come from the tunnel's `X-Forwarded-For` header, trusted only from
  cloudflared on this laptop, so per-student rate limits still work.
- Logins and the WebSocket accept requests only from the app's own address
  (`app/core/origins.py`), so other websites cannot act for a signed-in student.
- Production mode hides the API docs. The website has a strict Content-Security-Policy
  (only this server; no inline scripts), `X-Frame-Options: DENY`, `nosniff`, no referrer,
  microphone allowed only for this site; API answers are `no-store`.
- No secrets in the website: the SEA-LION key stays in `backend\.env` on the laptop.
- **Cloudflare decrypts the traffic** at its edge (that is how the tunnel gives HTTPS), so
  questions, voice recordings and answers pass through Cloudflare's network. Tell students
  and guardians (the user-testing consent script says so). Voice recordings are still never
  stored by MyETSI.
- Anyone with the address can open the site while it runs (it changes every start, and
  accounts are protected by passwords and login limits). Do not post it publicly.
- Keep Windows updated; the laptop is the server.

## Backups

- Automatic: one backup of `data\myetsi.db` on every `scripts.serve` start, in
  `backend\backups\` (git-ignored), newest 14 kept.
- By hand, any time (safe while running): `python -m scripts.backup_db` (`--list`, `--keep N`).
- Backups contain password hashes and learning history: keep them on this laptop or an
  encrypted USB drive, never in a public place.
- **Copy the backups folder to another device** now and then: if the laptop is lost, the
  backups on it are lost too.
- Restore: stop the server, then
  `copy backups\myetsi-YYYYMMDD-HHMMSS.db data\myetsi.db`, then start again.

## Troubleshooting

| Problem | What to do |
|---|---|
| `cloudflared was not found` | `winget install --id Cloudflare.cloudflared`, open a new terminal. |
| Address does not open on a phone yet | Wait about a minute (new addresses need a moment in DNS), try again. |
| `The Cloudflare tunnel closed` | Internet dropped: start again (new address). |
| `WARNING: LLM_API_KEY is not set` | Add it to `backend\.env`; the tutor is off without it. |
| Website looks old after changes | `python -m scripts.serve --build`; students reload the page. |
| Laptop very slow | `--threads 1`, close other programs. |
| Port in use | Another MyETSI is running, or use `--port 8001`. |

## Plan 9.4 production considerations

| Item | Status |
|---|---|
| No private API keys in frontend code | Done: key only in `backend\.env`. |
| HTTPS | Done: Cloudflare tunnel. |
| Protect WebSocket endpoints | Done: origin check, rate limits, size limits, idle timeout. |
| Request limits | Done: per student and app-wide (Phases 3-7); real IPs behind the tunnel. |
| Monitor resource usage | Per-question timings in the log (numbers only); measurements above. |
| Monitor free-tier quotas | SEA-LION 10/min app-wide limit with a clear "busy" message. |
| Handle sleeping services | No sleeping host. Laptop off = Cloudflare error page: announce session times. |
| Graceful failure messages | Done: Burmese messages for lost connection (auto-reconnect), busy tutor, speech off. |

Not done (not needed with the laptop decision): Cloudflare Pages, Supabase, pgvector, Row
Level Security (SQLite has none; authorization is enforced in the API). These come back if
MyETSI moves to a cloud server.
