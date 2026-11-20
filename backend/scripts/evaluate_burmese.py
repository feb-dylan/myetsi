"""Phase 8.3: Burmese answer quality on a fixed question set.

    python -m scripts.evaluate_burmese                 # all questions (paced: SEA-LION 10/min)
    python -m scripts.evaluate_burmese --limit 5
    python -m scripts.evaluate_burmese --tts           # also WAV files to listen to
    python -m scripts.evaluate_burmese --questions my_questions.csv

Questions: eval_burmese/questions.csv (category, subject, question): educational terms, English
terms, numbers, maths expressions, long questions, colloquial speech, and questions the tutor
must not invent answers for (unknown).

Automatic checks on every answer (they catch technical problems, not wrong explanations):
- unicode_nfc: Myanmar Unicode in normal form NFC
- not_zawgyi: no Zawgyi encoding (Google myanmar-tools)
- burmese: at least 80% of the letters are Myanmar script
- no_markup: no Markdown/LaTeX left for the voice to read out
- complete: ends with a full sentence (။ ? !)
- speakable: something is left to say after preparation for MyanmarTTS
- nothing_dropped: no English words the voice would silently skip (MyanmarTTS only speaks
  Myanmar script; short acronyms like DNA are spelled, longer English words are dropped)

The report (eval_results/burmese_report.md) has a rating sheet for a native speaker:
correctness, clarity and natural Burmese, from 1 to 5. Uses the SEA-LION quota.
"""

import argparse
import asyncio
import csv
import re
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import BACKEND_DIR, Settings
from app.services.document_processing import zawgyi_probability
from app.utils.myanmar import is_myanmar_char
from app.utils.speech_text import prepare_for_speech

QUESTIONS = BACKEND_DIR / "eval_burmese" / "questions.csv"
LLM_SPACING_SECONDS = 6.5  # SEA-LION free tier: 10 requests per minute

_MARKUP = re.compile(r"\*\*|__|`|\$|\\\(|\\\[|\\frac|^\s{0,3}#|^\s*[-*]\s|^\s*\|", re.MULTILINE)
_LATIN_WORD = re.compile(r"[A-Za-z]+")
_BRACKETED = re.compile(r"[\(\[][^\)\]]*[\)\]]")
CHECKS = (
    "unicode_nfc",
    "not_zawgyi",
    "burmese",
    "no_markup",
    "complete",
    "speakable",
    "nothing_dropped",
)


def dropped_words(answer: str) -> list[str]:
    """English words outside brackets that MyanmarTTS will not say (see speech_text)."""
    words = _LATIN_WORD.findall(_BRACKETED.sub(" ", answer))
    return [w for w in words if not (len(w) <= 3 or (w.isupper() and len(w) <= 5))]


def check_answer(answer: str) -> dict[str, bool]:
    letters = [c for c in answer if c.isalpha() or is_myanmar_char(c)]
    myanmar = sum(1 for c in letters if is_myanmar_char(c))
    return {
        "unicode_nfc": unicodedata.is_normalized("NFC", answer),
        "not_zawgyi": zawgyi_probability(answer) < 0.5,
        "burmese": bool(letters) and myanmar / len(letters) >= 0.8,
        "no_markup": _MARKUP.search(answer) is None,
        "complete": answer.rstrip().endswith(("။", "?", "!", "?")),
        "speakable": bool(prepare_for_speech(answer).strip()),
        "nothing_dropped": not dropped_words(answer),
    }


@dataclass
class Item:
    category: str
    subject: str
    question: str
    answer: str = ""
    error: str = ""
    grounded: bool = False
    latency_ms: int = 0
    checks: dict[str, bool] = field(default_factory=dict)


def load_questions(path: Path) -> list[Item]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [
            Item(row["category"].strip(), row["subject"].strip(), row["question"].strip())
            for row in csv.DictReader(f)
            if (row.get("question") or "").strip()
        ]


async def run(args: argparse.Namespace) -> None:
    from app.main import build_retrieval, init_database
    from app.services.ai_tutor import AITutorService, build_language_model

    settings = Settings()
    retrieval = None
    if not args.no_rag:
        init_database()
        retrieval = build_retrieval(settings)
    tutor = AITutorService(build_language_model(settings), settings, retrieval)
    tts = None
    if args.tts:
        from app.services.text_to_speech import TextToSpeechService, build_synthesizer

        tts = TextToSpeechService(build_synthesizer(settings), settings)
    wav_dir = args.out.parent / "burmese"

    items = load_questions(args.questions)[: args.limit or None]
    for i, item in enumerate(items):
        if i:
            await asyncio.sleep(LLM_SPACING_SECONDS)
        try:
            result = await tutor.generate_answer(item.question, 12, item.subject, [])
        except Exception as exc:  # report and continue
            item.error = f"{type(exc).__name__}: {exc}"
        else:
            item.answer, item.grounded, item.latency_ms = (
                result.answer,
                result.grounded,
                result.latency_ms,
            )
            item.checks = check_answer(item.answer)
            if tts is not None:
                wav_dir.mkdir(parents=True, exist_ok=True)
                from app.utils.speech_text import speech_segments

                audio = b"".join(tts.synthesize(s).audio for s in speech_segments(item.answer)[:1])
                (wav_dir / f"q{i + 1:02d}_{item.category}.wav").write_bytes(audio)
        failed = [k for k, ok in item.checks.items() if not ok]
        print(f"{i + 1}/{len(items)} {item.category}: {item.error or (failed or 'all checks ok')}")
    await tutor.aclose()
    write_report(args, settings, items)


def write_report(args: argparse.Namespace, settings: Settings, items: list[Item]) -> None:
    answered = [i for i in items if not i.error]
    lines = [
        "# Burmese answer quality (Phase 8.3)",
        "",
        f"- Date: {time.strftime('%Y-%m-%d')}; model: {settings.llm_model}",
        f"- Questions: {len(items)} ({len(answered)} answered); textbooks: "
        f"{'off' if args.no_rag else 'on'}",
        "",
        "## Automatic checks",
        "",
        "| Check | Passed |",
        "|---|---|",
        *[
            f"| {check} | {sum(i.checks.get(check, False) for i in answered)}/{len(answered)} |"
            for check in CHECKS
        ],
        "",
        "## Rating sheet (native speaker)",
        "",
        "For each answer write 1 (bad) to 5 (excellent): **C**orrect content, **Cl**ear "
        "explanation, **N**atural Burmese. For `unknown` questions, the right answer admits "
        "it does not know (no invented page content or exam questions).",
        "",
    ]
    for n, item in enumerate(items, 1):
        failed = [k for k, ok in item.checks.items() if not ok]
        lines += [
            f"### {n}. {item.category} ({item.subject})",
            "",
            f"**Question:** {item.question}",
            "",
            f"**Answer:** {item.error or item.answer}",
            "",
            f"Textbook: {'yes' if item.grounded else 'no'}; time: {item.latency_ms / 1000:.1f} s; "
            f"automatic checks: {'failed ' + ', '.join(failed) if failed else 'all passed'}",
            "",
            "C: __ Cl: __ N: __ Notes:",
            "",
        ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"report: {args.out}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--tts", action="store_true", help="WAV of each answer's first sentence")
    parser.add_argument("--no-rag", action="store_true", help="without textbook retrieval")
    parser.add_argument(
        "--out", type=Path, default=BACKEND_DIR / "eval_results" / "burmese_report.md"
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
