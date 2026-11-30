"""Check a running MyETSI server end to end and print PASS / FAIL for each feature.

Start the server first (another window):  python -m scripts.serve --local --threads 6
Then:                                     python -m scripts.smoke_test
Options: --url http://127.0.0.1:8000   --no-ai (skip the 3 checks that use the AI quota)

Uses the real models and (unless --no-ai) about 3 requests of the free AI quota. It does not
create accounts or change any data. Exit code 0 = everything required passed.
"""

import argparse
import json
import sys
import time

import httpx
from websockets.sync.client import connect

results: list[tuple[str, str, str]] = []  # (status, name, detail)


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"{status:<5} {name}" + (f"  - {detail}" if detail else ""), flush=True)


def check(name: str, ok: bool, detail: str = "", *, required: bool = True) -> bool:
    record("PASS" if ok else ("FAIL" if required else "WARN"), name, detail)
    return ok


def ask_ws(url: str, language: str, mode: str, question: str, timeout: float = 120) -> dict:
    """One question over the learning-session WebSocket; returns what came back."""
    ws_url = url.replace("http", "ws", 1) + "/ws/learning-session"
    out = {"answer": None, "audio": 0, "error": None, "transcript": None}
    with connect(ws_url, additional_headers={"Origin": url}, open_timeout=20) as ws:
        ws.send(
            json.dumps(
                {
                    "type": "start",
                    "grade": 12,
                    "subject": "biology",
                    "language": language,
                    "mode": mode,
                    "speak": True,
                }
            )
        )
        ready = json.loads(ws.recv(timeout=20))
        out["ready"] = ready
        ws.send(json.dumps({"type": "ask_text", "question": question, "turn": 1}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            frame = ws.recv(timeout=max(1, deadline - time.monotonic()))
            if isinstance(frame, bytes):
                out["audio"] += 1
                continue
            message = json.loads(frame)
            if message["type"] == "answer":
                out["answer"] = message
            elif message["type"] == "error":
                out["error"] = message.get("code")
                break
            elif message["type"] == "done":
                break
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--no-ai", action="store_true", help="skip the checks that use the AI")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    client = httpx.Client(base_url=url, timeout=120)

    print(f"MyETSI smoke test against {url}\n")

    # 1. Server and website
    try:
        health = client.get("/api/health").json()
    except httpx.HTTPError as exc:
        check("server is running", False, f"{exc}. Start: python -m scripts.serve --local")
        return 1
    check("server is running", health.get("status") == "ok")
    page = client.get("/")
    check(
        "website is served",
        page.status_code == 200 and "<div" in page.text,
        "" if page.status_code == 200 else "run serve with --build",
    )
    for path in ("/learn", "/study", "/library"):
        check(f"page {path} loads", client.get(path).status_code == 200)

    # 2. Voices (text-to-speech), Burmese and English
    sample = {"my": "ဒီအင်န်အေသည် နှစ်ထပ်လိမ်ပုံသဏ္ဌာန် ဖြစ်သည်။", "en": "Adenine always pairs with thymine."}
    wavs: dict[str, bytes] = {}
    for language, engine in (("my", "MyanmarTTS"), ("en", "piper")):
        r = client.post(
            "/api/speech/synthesize", json={"text": sample[language], "language": language}
        )
        ok = r.status_code == 200 and r.headers.get("content-type", "").startswith("audio/wav")
        if ok:
            wavs[language] = r.content
        voice = r.headers.get("x-tts-engine", str(r.status_code))
        seconds = r.headers.get("x-audio-duration", "?")
        check(
            f"{'Burmese' if language == 'my' else 'English'} voice",
            ok and engine in voice,
            f"{voice}, {seconds} s audio",
        )

    # 3. Speech recognition: feed the voices' own audio back in
    if "my" in wavs:
        r = client.post(
            "/api/speech/transcribe", content=wavs["my"], headers={"Content-Type": "audio/wav"}
        )
        text = r.json().get("text", "") if r.status_code == 200 else ""
        check("Burmese speech recognition", bool(text), text[:60] or str(r.status_code))
    if "en" in wavs:
        r = client.post(
            "/api/speech/transcribe?language=en",
            content=wavs["en"],
            headers={"Content-Type": "audio/wav"},
        )
        text = r.json().get("text", "") if r.status_code == 200 else ""
        words = {"adenine", "pairs", "with", "thymine", "always"}
        heard = sum(w in text.lower() for w in words)
        check("English speech recognition (Whisper)", heard >= 3, text or str(r.status_code))

    # 4. Library: books, summaries, quiz, answer check (no AI needed)
    books = client.get("/api/library/books", params={"grade": 12}).json().get("books", [])
    by_language = {b["language"]: b for b in books}
    for language, label in (("my", "Burmese"), ("en", "English")):
        book = by_language.get(language)
        if not check(
            f"{label} Biology book in the library",
            book is not None,
            "add it on the Library page (setup guide step 9)" if book is None else book["title"],
        ):
            continue
        check(
            f"{label} book summaries and quiz prepared",
            book["parts_ready"] == book["parts_total"] and book["parts_total"] > 0,
            f"{book['parts_ready']} of {book['parts_total']} parts, status {book['status']}",
        )
        summary = client.get(f"/api/library/books/{book['id']}/summary").json()
        parts = summary.get("parts", [])
        check(
            f"{label} summary",
            bool(parts) and bool(parts[0]["summary"]),
            f"{len(parts)} parts" if parts else "none ready yet",
        )
        quiz = client.get(f"/api/library/books/{book['id']}/quiz", params={"count": 5}).json()
        questions = quiz.get("questions", [])
        if check(f"{label} quiz questions", len(questions) >= 1, f"{len(questions)} questions"):
            q = questions[0]
            answer = client.post(f"/api/library/quiz/{q['id']}/answer", json={"index": 0}).json()
            check(
                f"{label} quiz answer check",
                answer.get("understood") is True
                and answer.get("correct_index") in range(4)
                and bool(answer.get("explanation")),
            )
            letter = "B" if language == "en" else "ခခွေး"
            spoken = client.post(
                f"/api/library/quiz/{q['id']}/answer", json={"text": letter}
            ).json()
            check(
                f"{label} spoken quiz answer understood ('{letter}' = second choice)",
                spoken.get("chosen_index") == 1,
            )

    # 5. AI tutor over the live connection (uses the AI quota)
    if args.no_ai:
        record("SKIP", "AI tutor checks", "--no-ai")
    else:
        result = ask_ws(url, "en", "book", "How many hydrogen bonds join guanine and cytosine?")
        ready = result.get("ready", {})
        check(
            "connection reports English speech ready",
            bool(ready.get("asr_en")) and bool(ready.get("tts_en")),
        )
        answer = (result["answer"] or {}).get("answer", "")
        if result["error"]:
            check(
                "English textbook question",
                False,
                f"error {result['error']} (llm_unavailable = check LLM_API_KEY in .env)",
            )
        else:
            check(
                "English textbook question answered",
                "three" in answer.lower(),
                answer[:90].replace("\n", " "),
            )
            check(
                "English answer cites the English book page 23",
                "page 23" in answer,
                "needs the English book (step 9)",
                required="en" in by_language,
            )
            check(
                "English answer spoken by the English voice",
                result["audio"] > 0,
                f"{result['audio']} audio pieces",
            )
        time.sleep(7)  # stay well under the free limit of 10 requests a minute

        result = ask_ws(url, "my", "book", "ဒီအင်န်အေမှာ အဒီနင်းက ဘာနဲ့ တွဲလဲ")
        answer = (result["answer"] or {}).get("answer", "")
        check(
            "Burmese textbook question answered",
            bool(answer) and not result["error"],
            (result["error"] or answer[:60]).replace("\n", " "),
        )
        check(
            "Burmese answer spoken by the Burmese voice",
            result["audio"] > 0,
            f"{result['audio']} audio pieces",
        )
        time.sleep(7)

        result = ask_ws(url, "en", "free", "What is AI?")
        message = result["answer"] or {}
        check(
            "General knowledge question answered (not from the book)",
            bool(message.get("answer"))
            and message.get("mode") == "free"
            and not message.get("grounded"),
            (result["error"] or message.get("answer", "")[:80]).replace("\n", " "),
        )

    failed = [r for r in results if r[0] == "FAIL"]
    warned = [r for r in results if r[0] == "WARN"]
    passed = [r for r in results if r[0] == "PASS"]
    print(f"\nSummary: {len(passed)} passed, {len(failed)} failed, {len(warned)} warnings")
    print(
        "RESULT: MyETSI WORKS on this computer"
        if not failed
        else "RESULT: NOT WORKING (see FAIL lines)"
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
