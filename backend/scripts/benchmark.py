"""Phase 8.4 performance benchmark: time, CPU and memory of every stage, with the real models.

    python -m scripts.benchmark                  # ASR + textbook search + TTS (no AI quota used)
    python -m scripts.benchmark --llm            # also the language model (uses SEA-LION quota,
                                                 #   about 6 requests, paced for the 10/min limit)
    python -m scripts.benchmark --threads 1      # simulate a small 1-CPU server

Spoken questions come from consented clips in eval_data/ (manifest.csv) when present.
Otherwise they are generated with MyanmarTTS: fine for measuring speed, not for judging
recognition accuracy (use scripts.evaluate_asr with real voices for that).

Writes eval_results/benchmark.md (+ .json). Questions and answers are not written to the
report, only numbers.
"""

import argparse
import asyncio
import csv
import json
import os
import platform
import statistics
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import psutil

from app.core.config import BACKEND_DIR, Settings
from app.utils.audio import AudioFormat

# Typical Grade 12 questions (subject, question). Short and long, with numbers and maths.
QUESTIONS = [
    ("biology", "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။"),
    ("chemistry", "ရေမော်လီကျူး တစ်ခုမှာ ဟိုက်ဒရိုဂျင် အက်တမ် ဘယ်နှလုံး ပါလဲ။"),
    ("mathematics", "x နှစ်ထပ် အနုတ် ငါး x အပေါင်း ခြောက် ညီမျှ သုည ကို ဘယ်လို ဖြေရှင်းရမလဲ။"),
    ("physics", "အရှိန် ဆယ် မီတာ ပါ စက္ကန့် နဲ့ သွားတဲ့ ကား က ငါး စက္ကန့် မှာ ဘယ်လောက် ခရီး ရောက်မလဲ။"),
    ("biology", "ဆဲလ် ကွဲပွားခြင်း မိုက်တိုးစစ် နဲ့ မီအိုးစစ် ဘာကွာလဲ။ ဥပမာ နဲ့ ရှင်းပြပေးပါ။"),
    ("myanmar", "ကဗျာ ရေးဖွဲ့ရာမှာ ကာရန် ဆိုတာ ဘာလဲ။"),
]
# Used for speech synthesis timing when the language model is not called.
SAMPLE_ANSWER = (
    "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းသည် အစိမ်းရောင် အပင်များက နေရောင်ခြည် စွမ်းအင်ကို အသုံးပြု၍ "
    "ကာဗွန်ဒိုင်အောက်ဆိုဒ်နှင့် ရေမှ ဂလူးကို့စ် ထုတ်လုပ်ခြင်း ဖြစ်ပါသည်။ "
    "ဤဖြစ်စဉ်တွင် အောက်ဆီဂျင်ကို ထုတ်လွှတ်ပါသည်။ "
    "ထို့ကြောင့် အပင်များသည် ကမ္ဘာပေါ်ရှိ သက်ရှိများ အတွက် အရေးကြီးပါသည်။"
)
LLM_SPACING_SECONDS = 6.5  # SEA-LION free tier: 10 requests per minute


@dataclass
class Stage:
    wall_ms: list[float] = field(default_factory=list)
    cpu_cores: list[float] = field(default_factory=list)
    rtf: list[float] = field(default_factory=list)
    """Real-time factor: processing time / audio length (< 1 is faster than real time)."""


class MemoryWatch:
    """Samples this process's memory (RSS) in the background to catch the peak."""

    def __init__(self, interval: float = 0.05):
        self.process = psutil.Process()
        self.peak = self.process.memory_info().rss
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(interval,), daemon=True)

    def _run(self, interval: float) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self.process.memory_info().rss)
            time.sleep(interval)

    def __enter__(self) -> "MemoryWatch":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join()

    def now(self) -> int:
        return self.process.memory_info().rss


@contextmanager
def measure(stage: Stage, audio_seconds: float | None = None):
    process = psutil.Process()
    cpu_before = sum(process.cpu_times()[:2])
    start = time.perf_counter()
    yield
    wall = time.perf_counter() - start
    cpu = sum(process.cpu_times()[:2]) - cpu_before
    stage.wall_ms.append(wall * 1000)
    if wall >= 0.05:  # CPU time of very short stages is too coarse to mean anything
        stage.cpu_cores.append(cpu / wall)
    if audio_seconds:
        stage.rtf.append(wall / audio_seconds)


def mb(n: float) -> str:
    return f"{n / 1024 / 1024:.0f} MB"


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def load_clips(data_dir: Path) -> list[tuple[str, bytes, AudioFormat]]:
    """Consented recordings listed in eval_data/manifest.csv (see its README)."""
    manifest = data_dir / "manifest.csv"
    if not manifest.is_file():
        return []
    clips = []
    with manifest.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            path = data_dir / row["file"]
            fmt = {".wav": AudioFormat.WAV, ".webm": AudioFormat.WEBM, ".ogg": AudioFormat.OGG}.get(
                path.suffix.lower()
            )
            if path.is_file() and fmt is not None:
                clips.append((row.get("subject") or "biology", path.read_bytes(), fmt))
    return clips


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--llm", action="store_true", help="also time the language model")
    parser.add_argument("--threads", type=int, default=None, help="CPU threads for ASR/TTS")
    parser.add_argument("--data", type=Path, default=BACKEND_DIR / "eval_data")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "eval_results" / "benchmark.md")
    args = parser.parse_args()
    asyncio.run(run(args))


async def run(args: argparse.Namespace) -> None:
    from app.main import build_retrieval, init_database
    from app.services.ai_tutor import AITutorService, build_language_model
    from app.services.speech_to_text import SpeechToTextService, build_recognizer
    from app.services.text_to_speech import TextToSpeechService, build_synthesizer
    from app.utils.speech_text import speech_segments

    overrides = {}
    if args.threads:
        overrides = {"asr_num_threads": args.threads, "tts_num_threads": args.threads}
    settings = Settings(**overrides)
    process = psutil.Process()
    memory: list[tuple[str, int]] = [("Python + app code", process.memory_info().rss)]
    loads: list[tuple[str, float]] = []

    def load(name: str, build: Callable):
        start = time.perf_counter()
        value = build()
        loads.append((name, time.perf_counter() - start))
        memory.append((f"+ {name}", process.memory_info().rss))
        print(f"loaded {name} in {loads[-1][1]:.1f} s, memory {mb(memory[-1][1])}")
        return value

    stt = load(
        "speech recognition (ASR)",
        lambda: SpeechToTextService(build_recognizer(settings), settings),
    )
    tts = load(
        "speech synthesis (TTS)", lambda: TextToSpeechService(build_synthesizer(settings), settings)
    )
    init_database()
    retrieval = load("embeddings + textbook index", lambda: build_retrieval(settings))
    tutor = None
    if args.llm:
        tutor = load(
            "language model client",
            lambda: AITutorService(build_language_model(settings), settings, retrieval),
        )

    clips = load_clips(args.data)
    source = "consented clips (eval_data)" if clips else "MyanmarTTS-generated questions"
    if not clips:
        for subject, question in QUESTIONS:
            clips.append((subject, tts.synthesize(question).audio, AudioFormat.WAV))

    stages = {
        name: Stage()
        for name in ("asr", "retrieval", "llm", "tts_first", "tts_total", "first_audio", "total")
    }
    # One warm-up run so one-off start-up costs do not distort the first question.
    stt.transcribe(clips[0][1], clips[0][2])
    with MemoryWatch() as watch:
        for i, (subject, audio, fmt) in enumerate(clips):
            st = stages
            started = time.perf_counter()
            result = stt.transcribe(audio, fmt)
            asr_seconds = time.perf_counter() - started
            st["asr"].wall_ms.append(asr_seconds * 1000)
            if result.duration_seconds:
                st["asr"].rtf.append(asr_seconds / result.duration_seconds)
            text = result.text or QUESTIONS[i % len(QUESTIONS)][1]
            with measure(st["retrieval"]):
                retrieval.retrieve_relevant_content(text, 12, subject)

            answer_text = SAMPLE_ANSWER
            llm_seconds = 0.0
            if tutor is not None:
                if i:
                    await asyncio.sleep(LLM_SPACING_SECONDS)
                with measure(st["llm"]):
                    answer = await tutor.generate_answer(text, 12, subject, [], spoken=True)
                answer_text = answer.answer
                llm_seconds = st["llm"].wall_ms[-1] / 1000

            segments = speech_segments(answer_text)
            spoken_seconds = 0.0
            tts_start = time.perf_counter()
            first_audio = None
            for index, segment in enumerate(segments):
                stage = st["tts_first"] if index == 0 else Stage()
                synth = None
                with measure(stage):
                    try:
                        synth = tts.synthesize(segment)
                    except ValueError:  # nothing to say in this segment
                        pass
                if synth is not None:
                    spoken_seconds += synth.duration_seconds
                    if first_audio is None:
                        first_audio = time.perf_counter() - tts_start
            tts_total = time.perf_counter() - tts_start
            st["tts_total"].wall_ms.append(tts_total * 1000)
            if spoken_seconds:
                st["tts_total"].rtf.append(tts_total / spoken_seconds)

            retrieval_seconds = st["retrieval"].wall_ms[-1] / 1000
            to_first_audio = asr_seconds + retrieval_seconds + llm_seconds + (first_audio or 0)
            st["first_audio"].wall_ms.append(to_first_audio * 1000)
            st["total"].wall_ms.append(
                (asr_seconds + retrieval_seconds + llm_seconds + tts_total) * 1000
            )
            print(f"question {i + 1}/{len(clips)}: first audio after {to_first_audio:.1f} s")
        peak = watch.peak

    if tutor is not None:
        await tutor.aclose()
    write_report(args, settings, source, len(clips), loads, memory, peak, stages)


def write_report(args, settings, source, count, loads, memory, peak, stages) -> None:
    labels = {
        "asr": "Speech recognition (per question)",
        "retrieval": "Textbook search",
        "llm": "Language model (SEA-LION, network)",
        "tts_first": "First spoken sentence (TTS)",
        "tts_total": "Whole spoken answer (TTS)",
        "first_audio": "**Question to first audio** (ASR + search + LLM + first TTS)",
        "total": "Question to last audio",
    }
    rows = []
    data = {}
    for key, stage in stages.items():
        if not stage.wall_ms:
            continue
        median = statistics.median(stage.wall_ms)
        p90 = pct(stage.wall_ms, 0.9)
        cores = f"{statistics.mean(stage.cpu_cores):.1f}" if stage.cpu_cores else "-"
        rtf = f"{statistics.median(stage.rtf):.2f}" if stage.rtf else "-"
        rows.append(
            f"| {labels[key]} | {median / 1000:.2f} s | {p90 / 1000:.2f} s | {rtf} | {cores} |"
        )
        data[key] = {"median_ms": median, "p90_ms": p90, "rtf": stage.rtf, "cores": stage.cpu_cores}

    cpu = platform.processor() or platform.machine()
    llm_note = f"timed ({settings.llm_model})" if args.llm else "not called (use --llm)"
    lines = [
        "# MyETSI performance benchmark (Phase 8.4)",
        "",
        f"- Date: {time.strftime('%Y-%m-%d %H:%M')}",
        f"- Machine: {cpu}, {psutil.cpu_count()} logical CPUs, "
        f"{mb(psutil.virtual_memory().total)} RAM, {platform.system()} {platform.release()}",
        f"- CPU threads for ASR/TTS: {args.threads or 'all (default)'}; "
        f"TTS steps: {settings.tts_steps}",
        f"- Questions: {count} ({source})",
        f"- Language model: {llm_note}",
        "",
        "## Time per stage",
        "",
        "RTF = processing time / audio length (below 1 = faster than real time). "
        "Cores = average CPU cores busy during the stage.",
        "",
        "| Stage | Median | 90th percentile | RTF | Cores |",
        "|---|---|---|---|---|",
        *rows,
        "",
        "Without `--llm`, add the language model time (typically 7-25 s with SEA-LION) to the "
        "first-audio time.",
        "",
        "## Model loading",
        "",
        "| Model | Load time |",
        "|---|---|",
        *[f"| {name} | {seconds:.1f} s |" for name, seconds in loads],
        "",
        "## Memory (resident set size of the server process)",
        "",
        "| After | Memory |",
        "|---|---|",
        *[f"| {name} | {mb(rss)} |" for name, rss in memory],
        f"| **Peak while answering** | **{mb(peak)}** |",
        "",
        f"Render Free has 512 MB: {'fits' if peak < 450 * 1024 * 1024 else '**does not fit**'} "
        "(keeping about 60 MB headroom). See docs/PERFORMANCE.md for options.",
        "",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    args.out.with_suffix(".json").write_text(
        json.dumps(
            {
                "stages": data,
                "memory": memory,
                "peak": peak,
                "loads": loads,
                "threads": args.threads,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nreport: {args.out}")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    main()
