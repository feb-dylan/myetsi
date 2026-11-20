"""Compare candidate language models as a Burmese Grade 12 tutor and write a Markdown report.

Usage (from backend/):
    python -m scripts.evaluate_llm
    python -m scripts.evaluate_llm --candidates sealion-qwen-27b,gemma3-local
    python -m scripts.evaluate_llm --only bio-1,math-1 --out eval_results/llm_quick.md

Inputs:
    eval_llm/questions.json   Burmese questions (multi-turn items test follow-ups)
    eval_llm/candidates.json  OpenAI-compatible endpoints; API keys come from backend/.env
                              via each candidate's `api_key_env`.

Every candidate gets the real tutor system prompt (app.services.tutor_prompts), so this tests
what students will actually receive. Follow-up turns include the candidate's own earlier
answers, exactly like a real conversation.

Automatic checks (a human still has to rate the Burmese):
- Myanmar ratio: share of letters that are Myanmar script (low = answered in English).
- Format issues: Markdown, LaTeX or bullet symbols that a screen reader would read aloud.
- Truncated: the answer hit max_tokens.
- Latency per answer.
"""

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

from app.core.curriculum import SUBJECTS
from app.services.llm import ChatMessage, LLMError, LLMRateLimitedError
from app.services.llm.openai_compatible import OpenAICompatibleModel
from app.services.tutor_prompts import PROMPT_VERSION, build_system_prompt
from app.utils.myanmar import is_myanmar_char

BACKEND_DIR = Path(__file__).resolve().parent.parent
GRADE = 12
RATE_LIMIT_WAIT_SECONDS = 65.0

# Things a screen reader would read out literally, or that break spoken flow.
_FORMAT_PATTERNS = {
    "markdown-heading": re.compile(r"^\s*#{1,6}\s", re.MULTILINE),
    "bold/italic": re.compile(r"\*\*|__|(?<!\w)\*(?!\s)"),
    "bullet": re.compile(r"^\s*[-*•]\s", re.MULTILINE),
    "table": re.compile(r"\|.*\|"),
    "latex": re.compile(r"\$[^$]+\$|\\\(|\\\[|\\frac|\\times|\^\{"),
    "emoji": re.compile("[\U0001f300-\U0001faff☀-➿]"),
}


@dataclass
class Turn:
    question: str
    answer: str = ""
    latency_ms: int = 0
    finish_reason: str | None = None
    error: str = ""


@dataclass
class ItemResult:
    item_id: str
    candidate: str
    turns: list[Turn] = field(default_factory=list)


def myanmar_ratio(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha() or is_myanmar_char(ch)]
    if not letters:
        return 0.0
    return sum(is_myanmar_char(ch) for ch in letters) / len(letters)


def format_issues(text: str) -> list[str]:
    return [name for name, pattern in _FORMAT_PATTERNS.items() if pattern.search(text)]


class Pacer:
    """Keeps at least `interval` seconds between requests (free-tier rate limits)."""

    def __init__(self, interval: float):
        self.interval = interval
        self._last = 0.0

    async def wait(self) -> None:
        delay = self._last + self.interval - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        self._last = time.monotonic()


async def run_candidate(
    cand: dict, items: list[dict], api_key: str | None, max_tokens: int, temperature: float
) -> list[ItemResult]:
    model = OpenAICompatibleModel(
        base_url=cand["base_url"],
        model=cand["model"],
        api_key=api_key,
        timeout_seconds=120,
        extra_body=cand.get("extra_body"),
    )
    pacer = Pacer(float(cand.get("min_interval_seconds", 0)))
    results: list[ItemResult] = []
    try:
        for item in items:
            result = ItemResult(item["id"], cand["id"])
            messages = [ChatMessage("system", build_system_prompt(GRADE, item["subject"]))]
            for question in item["turns"]:
                turn = Turn(question)
                messages.append(ChatMessage("user", question))
                for attempt in (1, 2):
                    await pacer.wait()
                    try:
                        completion = await model.complete(
                            messages, max_tokens=max_tokens, temperature=temperature
                        )
                    except LLMRateLimitedError as exc:
                        if attempt == 2:
                            turn.error = exc.code
                            break
                        wait = exc.retry_after_seconds or RATE_LIMIT_WAIT_SECONDS
                        print(f"  rate limited, waiting {wait:.0f}s", file=sys.stderr)
                        await asyncio.sleep(wait)
                        continue
                    except LLMError as exc:
                        turn.error = f"{exc.code}: {exc.message}"
                        break
                    turn.answer = completion.text
                    turn.latency_ms = completion.latency_ms
                    turn.finish_reason = completion.finish_reason
                    break
                result.turns.append(turn)
                status = "error" if turn.error else f"{turn.latency_ms} ms"
                print(f"  {item['id']} turn {len(result.turns)}: {status}", file=sys.stderr)
                if turn.error:
                    break  # a follow-up without the earlier answer would be meaningless
                messages.append(ChatMessage("assistant", turn.answer))
            results.append(result)
    finally:
        await model.aclose()
    return results


def summarize(results: list[ItemResult]) -> dict[str, object]:
    turns = [t for r in results for t in r.turns]
    ok = [t for t in turns if not t.error]
    return {
        "answered": len(ok),
        "errors": len(turns) - len(ok),
        "median_latency_s": round(statistics.median(t.latency_ms for t in ok) / 1000, 1)
        if ok
        else None,
        "myanmar_ratio": round(statistics.mean(myanmar_ratio(t.answer) for t in ok), 2)
        if ok
        else None,
        "format_issues": sum(bool(format_issues(t.answer)) for t in ok),
        "truncated": sum(t.finish_reason == "length" for t in ok),
    }


def quote(text: str) -> str:
    return "\n".join(f"> {line}" if line.strip() else ">" for line in text.splitlines())


def write_report(
    path: Path,
    candidates: list[dict],
    items: list[dict],
    results: dict[str, list[ItemResult]],
    max_tokens: int,
    temperature: float,
) -> None:
    lines = [
        "# AI tutor model evaluation (Grade 12)",
        "",
        f"Date: {date.today().isoformat()} · Prompt version: {PROMPT_VERSION} · "
        f"max_tokens={max_tokens} · temperature={temperature}",
        "",
        "Automatic checks only. **A native Burmese speaker must rate every answer** "
        "(1 = wrong or not understandable, 3 = correct but awkward, 5 = correct, natural, "
        "right level). Also mark: invented facts, invented textbook content, Zawgyi or broken "
        "text, too long to listen to.",
        "",
        "## Summary",
        "",
        "| Candidate | Answered | Errors | Median latency (s) | Myanmar ratio "
        "| Format issues | Truncated |",
        "|---|---|---|---|---|---|---|",
    ]
    for cand in candidates:
        s = summarize(results[cand["id"]])
        lines.append(
            f"| {cand['label']} (`{cand['model']}`) | {s['answered']} | {s['errors']} "
            f"| {s['median_latency_s']} | {s['myanmar_ratio']} | {s['format_issues']} "
            f"| {s['truncated']} |"
        )

    by_id = {c["id"]: {r.item_id: r for r in results[c["id"]]} for c in candidates}
    for item in items:
        subject = SUBJECTS[item["subject"]].name_en
        lines += ["", f"## {item['id']} · {subject} · {item['category']}", ""]
        lines.append(f"**Good answer:** {item['expect']}")
        for cand in candidates:
            result = by_id[cand["id"]].get(item["id"])
            lines += ["", f"### {cand['label']}", ""]
            if result is None:
                lines.append("_Not run._")
                continue
            for n, turn in enumerate(result.turns, 1):
                lines += [f"**Student (turn {n}):** {turn.question}", ""]
                if turn.error:
                    lines += [f"_Error: {turn.error}_", ""]
                    continue
                notes = [f"{turn.latency_ms / 1000:.1f} s"]
                notes.append(f"Myanmar ratio {myanmar_ratio(turn.answer):.2f}")
                notes += format_issues(turn.answer)
                if turn.finish_reason == "length":
                    notes.append("TRUNCATED")
                lines += [quote(turn.answer), "", f"_{' · '.join(notes)}_", ""]
            lines.append("Rating (1-5): ___ · Notes: ___")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--questions", type=Path, default=BACKEND_DIR / "eval_llm/questions.json")
    parser.add_argument(
        "--candidates-file", type=Path, default=BACKEND_DIR / "eval_llm/candidates.json"
    )
    parser.add_argument("--candidates", help="Comma-separated IDs (default: enabled ones).")
    parser.add_argument("--only", help="Comma-separated question IDs.")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "eval_results/llm_report.md")
    parser.add_argument("--max-tokens", type=int, default=800)
    parser.add_argument("--temperature", type=float, default=0.3)
    args = parser.parse_args()

    items = json.loads(args.questions.read_text(encoding="utf-8"))["items"]
    if args.only:
        wanted = set(args.only.split(","))
        items = [i for i in items if i["id"] in wanted]
    all_candidates = json.loads(args.candidates_file.read_text(encoding="utf-8"))["candidates"]
    if args.candidates:
        wanted = set(args.candidates.split(","))
        candidates = [c for c in all_candidates if c["id"] in wanted]
    else:
        candidates = [c for c in all_candidates if c.get("enabled")]

    env = dotenv_values(BACKEND_DIR / ".env")
    runnable: list[tuple[dict, str | None]] = []
    for cand in candidates:
        key_name = cand.get("api_key_env")
        key = env.get(key_name) if key_name else None
        if key_name and not key:
            print(f"skip {cand['id']}: {key_name} is not set in backend/.env", file=sys.stderr)
            continue
        runnable.append((cand, key))
    if not runnable or not items:
        print("Nothing to run.", file=sys.stderr)
        return 1

    results: dict[str, list[ItemResult]] = {}
    for cand, key in runnable:
        print(f"{cand['id']} ({cand['model']})", file=sys.stderr)
        results[cand["id"]] = asyncio.run(
            run_candidate(cand, items, key, args.max_tokens, args.temperature)
        )

    ran = [c for c, _ in runnable]
    write_report(args.out, ran, items, results, args.max_tokens, args.temperature)
    raw = args.out.with_suffix(".json")
    raw.write_text(
        json.dumps(
            {cid: [asdict(r) for r in rs] for cid, rs in results.items()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Report: {args.out}\nRaw answers: {raw}", file=sys.stderr)
    for cand in ran:
        print(f"{cand['id']}: {summarize(results[cand['id']])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
