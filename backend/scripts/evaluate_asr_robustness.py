"""Phase 8.3: how speech recognition holds up in harder conditions.

    python -m scripts.evaluate_asr_robustness                    # consented clips in eval_data/
    python -m scripts.evaluate_asr_robustness --noise-file rain.wav   # real background noise
    python -m scripts.evaluate_asr_robustness --synthetic        # no clips: MyanmarTTS voice

Every clip is recognised as recorded and again with:
- background noise at 20, 10 and 5 dB SNR (white noise, or a real recording given with
  --noise-file, e.g. a classroom, street, rain or fan; 5 dB = very noisy),
- faster and slower speech (x1.15 and x0.85, tape-style: the pitch changes too),
- a quiet voice (-20 dB, e.g. far from the microphone),
- phone-quality audio (300-3400 Hz).

This complements real recordings with different accents and speeds (eval_data/README.md):
synthetic changes are not a substitute for them. `--synthetic` uses the MyanmarTTS voice
and only shows the trend between conditions, not real accuracy.

Writes eval_results/asr_robustness.md. Uses the same SER/CER as scripts.evaluate_asr.
"""

import argparse
import io
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import av
import numpy as np

from app.core.config import BACKEND_DIR, Settings
from app.services.asr.freococo import FreococoASR
from app.services.audio_processor import AudioError, preprocess
from app.utils.myanmar import join_syllables, segment_syllables
from scripts.evaluate_asr import Row, edit_distance, load_manifest

SAMPLE_RATE = 16_000
SYNTHETIC_SENTENCES = [
    "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ",
    "ရေမော်လီကျူး တစ်ခုမှာ အက်တမ် ဘယ်နှလုံး ပါလဲ",
    "ဆဲလ် ကွဲပွားခြင်း အကြောင်း ရှင်းပြပေးပါ",
    "ကဗျာ ရေးဖွဲ့ရာမှာ ကာရန် ဆိုတာ ဘာလဲ",
    "အရှိန် နဲ့ အလျင် ဘာကွာလဲ",
    "မြန်မာ နိုင်ငံ ရဲ့ မြို့တော် က ဘယ်မြို့ လဲ",
]


# --- audio changes ------------------------------------------------------------------------


def add_noise(
    samples: np.ndarray, snr_db: float, rng: np.random.Generator, noise: np.ndarray | None = None
) -> np.ndarray:
    """Mix in noise so that speech power / noise power = snr_db (in decibels)."""
    if noise is None or noise.size == 0:
        noise = rng.standard_normal(samples.size).astype(np.float32)
    else:
        start = int(rng.integers(0, max(1, noise.size - samples.size)))
        noise = np.resize(noise[start:], samples.size).astype(np.float32)
    signal_power = float(np.mean(samples**2)) or 1e-12
    noise_power = float(np.mean(noise**2)) or 1e-12
    scale = np.sqrt(signal_power / (noise_power * 10 ** (snr_db / 10)))
    return (samples + noise * scale).astype(np.float32)


def change_speed(samples: np.ndarray, factor: float) -> np.ndarray:
    """Play faster (factor > 1) or slower (< 1) by resampling; the pitch changes too."""
    length = max(1, round(samples.size / factor))
    positions = np.linspace(0, samples.size - 1, length)
    return np.interp(positions, np.arange(samples.size), samples).astype(np.float32)


def change_volume(samples: np.ndarray, db: float) -> np.ndarray:
    return (samples * 10 ** (db / 20)).astype(np.float32)


def phone_band(samples: np.ndarray, low: float = 300, high: float = 3400) -> np.ndarray:
    """Keep only the telephone band (cheap phone microphones, calls)."""
    spectrum = np.fft.rfft(samples)
    freqs = np.fft.rfftfreq(samples.size, 1 / SAMPLE_RATE)
    spectrum[(freqs < low) | (freqs > high)] = 0
    return np.fft.irfft(spectrum, n=samples.size).astype(np.float32)


def conditions(
    rng: np.random.Generator, noise: np.ndarray | None
) -> list[tuple[str, Callable[[np.ndarray], np.ndarray]]]:
    kind = "recorded noise" if noise is not None else "white noise"
    return [
        ("clean (as recorded)", lambda s: s),
        (f"{kind}, 20 dB SNR (some noise)", lambda s: add_noise(s, 20, rng, noise)),
        (f"{kind}, 10 dB SNR (noisy room)", lambda s: add_noise(s, 10, rng, noise)),
        (f"{kind}, 5 dB SNR (very noisy)", lambda s: add_noise(s, 5, rng, noise)),
        ("faster speech (x1.15)", lambda s: change_speed(s, 1.15)),
        ("slower speech (x0.85)", lambda s: change_speed(s, 0.85)),
        ("quiet voice (-20 dB)", lambda s: change_volume(s, -20)),
        ("phone quality (300-3400 Hz)", phone_band),
    ]


# --- evaluation ---------------------------------------------------------------------------


def decode_bytes(data: bytes) -> np.ndarray:
    with av.open(io.BytesIO(data)) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        frames = [o for fr in container.decode(audio=0) for o in resampler.resample(fr)]
        frames += resampler.resample(None)
    return np.concatenate([f.to_ndarray().reshape(-1) for f in frames])


@dataclass
class Score:
    syl_edits: int = 0
    syl_total: int = 0
    char_edits: int = 0
    char_total: int = 0
    failed: int = 0
    examples: list[tuple[str, str]] = field(default_factory=list)

    def add(self, reference: str, hypothesis: str) -> None:
        ref_syl = segment_syllables(reference.replace(" ", ""))
        hyp_syl = segment_syllables(hypothesis)
        self.syl_edits += edit_distance(ref_syl, hyp_syl)
        self.syl_total += len(ref_syl)
        ref_chars = list(reference.replace(" ", ""))
        self.char_edits += edit_distance(ref_chars, list(hypothesis.replace(" ", "")))
        self.char_total += len(ref_chars)
        if len(self.examples) < 3:
            self.examples.append((reference, hypothesis))

    @staticmethod
    def rate(edits: int, total: int) -> str:
        return f"{edits / total:.1%}" if total else "n/a"


def load_clips(args: argparse.Namespace) -> tuple[list[tuple[Row, np.ndarray]], str]:
    if args.synthetic:
        from app.services.text_to_speech import TextToSpeechService, build_synthesizer

        settings = Settings()
        tts = TextToSpeechService(build_synthesizer(settings), settings)
        clips = [
            (Row(f"tts_{i}", text, {}), decode_bytes(tts.synthesize(text).audio))
            for i, text in enumerate(SYNTHETIC_SENTENCES)
        ]
        return clips, "MyanmarTTS voice (synthetic: trend only, not real accuracy)"
    rows = load_manifest(args.data)
    clips = [(row, decode_bytes((args.data / row.file).read_bytes())) for row in rows]
    return clips, f"{len(clips)} consented recordings in {args.data.name}/"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--data", type=Path, default=BACKEND_DIR / "eval_data")
    parser.add_argument("--synthetic", action="store_true", help="use MyanmarTTS audio")
    parser.add_argument("--noise-file", type=Path, help="real background noise recording")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--out", type=Path, default=BACKEND_DIR / "eval_results" / "asr_robustness.md"
    )
    args = parser.parse_args()

    settings = Settings()
    engine = FreococoASR(settings.asr_model_path)
    clips, source = load_clips(args)
    noise = decode_bytes(args.noise_file.read_bytes()) if args.noise_file else None
    rng = np.random.default_rng(args.seed)

    scores: dict[str, Score] = {}
    started = time.perf_counter()
    for name, change in conditions(rng, noise):
        score = scores.setdefault(name, Score())
        for row, samples in clips:
            try:
                audio = preprocess(change(samples), normalize=settings.normalize_audio)
                hypothesis = join_syllables(engine.recognize(audio.samples))
            except AudioError:  # e.g. no speech found any more
                hypothesis = ""
                score.failed += 1
            score.add(row.reference, hypothesis)
        print(f"{name}: SER {Score.rate(score.syl_edits, score.syl_total)}")

    clean = scores["clean (as recorded)"]
    base = clean.syl_edits / clean.syl_total if clean.syl_total else 0.0
    lines = [
        "# Speech recognition robustness (Phase 8.3)",
        "",
        f"- Date: {time.strftime('%Y-%m-%d')}; engine: {engine.name}",
        f"- Audio: {source}",
        f"- Time: {time.perf_counter() - started:.0f} s; seed {args.seed}",
        "",
        "SER = syllable error rate (lower is better). 'No speech' = the clip was rejected "
        "(silence detection) and counts as fully wrong.",
        "",
        "| Condition | SER | Change vs clean | CER | No speech |",
        "|---|---|---|---|---|",
    ]
    for name, s in scores.items():
        ser = s.syl_edits / s.syl_total if s.syl_total else 0.0
        lines.append(
            f"| {name} | {Score.rate(s.syl_edits, s.syl_total)} | {ser - base:+.1%} | "
            f"{Score.rate(s.char_edits, s.char_total)} | {s.failed} |"
        )
    lines += ["", "## Examples (reference -> recognised)", ""]
    for name, s in scores.items():
        lines.append(f"**{name}**")
        lines += [f"- {ref} -> {hyp or '(nothing)'}" for ref, hyp in s.examples]
        lines.append("")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"report: {args.out}")


if __name__ == "__main__":
    main()
