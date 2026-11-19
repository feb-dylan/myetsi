"""Evaluate Burmese ASR engines on real recordings and write a Markdown report.

Usage (from backend/):
    python -m scripts.evaluate_asr
    python -m scripts.evaluate_asr --engines \
        freococo-myanmar_asr,freococo-myanmar_asr_google_openslr80
    python -m scripts.evaluate_asr --data eval_data --out eval_results/asr_report.md --no-normalize

Data: put audio files in eval_data/ plus eval_data/manifest.csv (UTF-8), see
eval_data/manifest.example.csv. Required columns: file, reference.
Optional grouping columns: speaker, gender, speed, noise, device.

Metrics:
- SER (syllable error rate): edit distance over syllables / reference syllables. Both
  reference and hypothesis are segmented with the same rule (app.utils.myanmar), so the
  model's own tokenization does not bias the score. This is the metric the model card uses.
- CER (character error rate), spaces ignored, as a secondary metric.
- RTF (real-time factor): processing time / audio length. Below 1.0 is faster than real time.
"""

import argparse
import csv
import io
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import av
import numpy as np

from app.services.asr.freococo import FreococoASR
from app.services.audio_processor import AudioError, preprocess
from app.utils.myanmar import join_syllables, segment_syllables

BACKEND_DIR = Path(__file__).resolve().parent.parent
GROUP_COLUMNS = ("gender", "speed", "noise", "device", "speaker")


@dataclass
class Row:
    file: str
    reference: str
    meta: dict[str, str]


@dataclass
class Result:
    row: Row
    hypothesis: str = ""
    syl_edits: int = 0
    syl_total: int = 0
    char_edits: int = 0
    char_total: int = 0
    audio_seconds: float = 0.0
    processing_seconds: float = 0.0
    error: str = ""

    @property
    def ser(self) -> float:
        return self.syl_edits / self.syl_total if self.syl_total else 0.0


@dataclass
class EngineReport:
    name: str
    load_seconds: float
    results: list[Result] = field(default_factory=list)


def edit_distance(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def load_manifest(data_dir: Path) -> list[Row]:
    path = data_dir / "manifest.csv"
    if not path.is_file():
        sys.exit(f"Missing {path}. Copy manifest.example.csv and fill it in.")
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for line in csv.DictReader(f):
            if not (line.get("file") or "").strip():
                continue
            meta = {k: (line.get(k) or "").strip() for k in GROUP_COLUMNS}
            rows.append(Row(line["file"].strip(), (line.get("reference") or "").strip(), meta))
    if not rows:
        sys.exit(f"{path} has no rows.")
    return rows


def decode_file(path: Path, sample_rate: int = 16_000) -> np.ndarray:
    """Decode any format FFmpeg supports (mp3, m4a, wav, webm, ...) to mono float32."""
    with av.open(io.BytesIO(path.read_bytes())) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
        frames = [o for fr in container.decode(audio=0) for o in resampler.resample(fr)]
        frames += resampler.resample(None)
    return np.concatenate([f.to_ndarray().reshape(-1) for f in frames])


def evaluate(engine_dir: Path, rows: list[Row], data_dir: Path, normalize: bool) -> EngineReport:
    started = time.perf_counter()
    engine = FreococoASR(engine_dir)
    report = EngineReport(engine.name, time.perf_counter() - started)

    engine.recognize(np.zeros(16_000, dtype=np.float32))  # warm-up, excluded from timing

    for row in rows:
        result = Result(row)
        ref_syl = segment_syllables(row.reference.replace(" ", ""))
        ref_chars = list(row.reference.replace(" ", ""))
        result.syl_total, result.char_total = len(ref_syl), len(ref_chars)
        try:
            samples = decode_file(data_dir / row.file)
            result.audio_seconds = samples.size / 16_000
            audio = preprocess(samples, normalize=normalize)
            t0 = time.perf_counter()
            tokens = engine.recognize(audio.samples)
            result.processing_seconds = time.perf_counter() - t0
            result.hypothesis = join_syllables(tokens)
        except (AudioError, av.FFmpegError, FileNotFoundError, ValueError) as exc:
            result.error = f"{type(exc).__name__}: {exc}"
        hyp_syl = segment_syllables(result.hypothesis)
        result.syl_edits = edit_distance(ref_syl, hyp_syl)
        result.char_edits = edit_distance(ref_chars, list(result.hypothesis.replace(" ", "")))
        report.results.append(result)
        status = result.error or f"SER {result.ser:.1%}"
        print(f"  [{engine.name}] {row.file}: {status}")
    return report


def pct(edits: int, total: int) -> str:
    return f"{edits / total:.1%}" if total else "n/a"


def summarize(results: list[Result]) -> tuple[str, str, str, str]:
    se = sum(r.syl_edits for r in results)
    st = sum(r.syl_total for r in results)
    ce = sum(r.char_edits for r in results)
    ct = sum(r.char_total for r in results)
    timed = [r for r in results if r.audio_seconds and not r.error]
    rtf = (
        f"{sum(r.processing_seconds for r in timed) / sum(r.audio_seconds for r in timed):.3f}"
        if timed
        else "n/a"
    )
    return pct(se, st), pct(ce, ct), rtf, str(len(results))


def write_report(reports: list[EngineReport], out: Path, normalize: bool) -> None:
    lines = [
        "# Burmese ASR evaluation report",
        "",
        f"- Date: {date.today().isoformat()}",
        f"- Clips: {len(reports[0].results)}",
        f"- Volume normalization: {'on' if normalize else 'off'}",
        "- Metrics: SER = syllable error rate (primary), CER = character error rate, "
        "RTF = processing time / audio length (CPU, this machine).",
        "",
        "## Overall",
        "",
        "| Engine | SER | CER | RTF | p95 latency | Model load | Clips |",
        "|---|---|---|---|---|---|---|",
    ]
    for rep in reports:
        ser, cer, rtf, n = summarize(rep.results)
        times = sorted(r.processing_seconds for r in rep.results if not r.error)
        p95 = f"{times[int(0.95 * (len(times) - 1))] * 1000:.0f} ms" if times else "n/a"
        lines.append(
            f"| {rep.name} | {ser} | {cer} | {rtf} | {p95} | {rep.load_seconds:.1f} s | {n} |"
        )

    for column in GROUP_COLUMNS:
        values = sorted({r.row.meta[column] for r in reports[0].results if r.row.meta[column]})
        if len(values) < 2:
            continue
        lines += ["", f"## SER by {column}", "", "| Engine | " + " | ".join(values) + " |"]
        lines.append("|---|" + "---|" * len(values))
        for rep in reports:
            cells = []
            for v in values:
                group = [r for r in rep.results if r.row.meta[column] == v]
                cells.append(f"{summarize(group)[0]} ({len(group)})")
            lines.append(f"| {rep.name} | " + " | ".join(cells) + " |")

    for rep in reports:
        lines += [
            "",
            f"## Per clip: {rep.name}",
            "",
            "| File | Reference | Recognized | SER | Note |",
            "|---|---|---|---|---|",
        ]
        for r in rep.results:
            lines.append(
                f"| {r.row.file} | {r.row.reference} | {r.hypothesis} | "
                f"{pct(r.syl_edits, r.syl_total)} | {r.error} |"
            )

    lines += [
        "",
        "## Known limitations",
        "",
        "- The freococo vocabulary contains only Burmese syllables: English words "
        "(e.g. 'Photosynthesis') cannot be recognized and will appear as Burmese "
        "syllables or be dropped.",
        "- Greedy CTC decoding, whole-utterance (no streaming).",
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport written to {out}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--data", type=Path, default=BACKEND_DIR / "eval_data")
    parser.add_argument(
        "--engines", default="freococo-myanmar_asr", help="model dirs under models/"
    )
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "eval_results" / "asr_report.md")
    parser.add_argument("--no-normalize", action="store_true", help="disable peak normalization")
    args = parser.parse_args()

    rows = load_manifest(args.data)
    reports = []
    for name in (e.strip() for e in args.engines.split(",") if e.strip()):
        model_dir = BACKEND_DIR / "models" / name
        print(f"Evaluating {name} on {len(rows)} clips…")
        reports.append(evaluate(model_dir, rows, args.data, normalize=not args.no_normalize))
    write_report(reports, args.out, normalize=not args.no_normalize)
    for rep in reports:
        ser, cer, rtf, _ = summarize(rep.results)
        print(f"{rep.name}: SER {ser}, CER {cer}, RTF {rtf}")


if __name__ == "__main__":
    main()
