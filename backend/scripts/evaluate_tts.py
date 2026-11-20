"""Generate Burmese test sentences with the TTS engine and write WAV files + a report.

Usage (from backend/):
    python -m scripts.evaluate_tts
    python -m scripts.evaluate_tts --steps 8,12 --out eval_results/tts

Listen to the WAV files and rate them (plan 4.1): pronunciation, naturalness, speaking
speed, long sentences, educational terms. The report gives CPU time per sentence:
RTF (real-time factor) = processing time / audio length; below 1.0 is faster than real time.
"""

import argparse
import sys
import time
from datetime import date
from pathlib import Path

from app.core.config import Settings
from app.services.text_to_speech import encode_wav
from app.services.tts.myanmartts import MyanmarTTSEngine
from app.utils.speech_text import prepare_for_speech

BACKEND_DIR = Path(__file__).resolve().parent.parent

SENTENCES = [
    ("short", "မင်္ဂလာပါ။ ကျွန်တော်က သင့်ရဲ့ AI ဆရာ ဖြစ်ပါတယ်။"),
    ("biology", "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ အပင်တွေက နေရောင်ခြည်ကို သုံးပြီး အစာချက်တဲ့ ဖြစ်စဉ်ပါ။"),
    ("chemistry", "ရေမော်လီကျူး တစ်ခုမှာ ဟိုက်ဒရိုဂျင် အက်တမ် နှစ်ခုနဲ့ အောက်ဆီဂျင် အက်တမ် တစ်ခု ပါဝင်ပါတယ်။"),
    ("maths", "x နှစ်ထပ် အနုတ် ၅x အပေါင်း ၆ = ၀ ဆိုရင် x က ၂ ဒါမှမဟုတ် ၃ ဖြစ်ပါတယ်။"),
    ("acronyms", "DNA နဲ့ RNA ဟာ ဆဲလ်ထဲမှာ ရှိတဲ့ မျိုးရိုးဗီဇ ဆိုင်ရာ ဓာတ်ပစ္စည်းတွေ ဖြစ်ပါတယ်။"),
    ("numbers", "ကီလိုဂရမ် ၂ လေးတဲ့ အရာကို နယူတန် ၁၀ အားနဲ့ တွန်းရင် အရှိန်က ၅ ဖြစ်ပါတယ်။"),
    (
        "long",
        "ပထမအဆင့်မှာ ညီမျှခြင်းကို မြှောက်လဒ်ပုံစံ ပြောင်းပါမယ်၊ ဒုတိယအဆင့်မှာ အုပ်စုတစ်ခုချင်းစီကို "
        "သုညနဲ့ ညီမျှစေပါမယ်၊ တတိယအဆင့်မှာ x ရဲ့ တန်ဖိုးတွေကို ရှာပြီး အဖြေကို စစ်ဆေးပါမယ်။",
    ),
    ("honesty", "ကျွန်တော်က ဖတ်စာအုပ်ကို မမြင်နိုင်ပါဘူး။ ဒါပေမဲ့ ဒီခေါင်းစဉ်ကို ရှင်းပြပေးနိုင်ပါတယ်။"),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--steps", default="8,12", help="Comma-separated step counts.")
    parser.add_argument("--out", type=Path, default=BACKEND_DIR / "eval_results/tts")
    args = parser.parse_args()

    settings = Settings()
    args.out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# TTS evaluation (MyanmarTTS)",
        "",
        f"Date: {date.today().isoformat()} · Engine: {settings.tts_model_path.name} · "
        f"Output: {settings.tts_output_sample_rate} Hz WAV",
        "",
        "Listen to each file and rate 1-5: pronunciation, naturalness, speed, clarity of "
        "technical terms. Note any skipped or wrong words.",
        "",
        "| Sentence | Steps | Audio (s) | CPU (s) | RTF | File | Rating |",
        "|---|---|---|---|---|---|---|",
    ]
    for steps in (int(s) for s in args.steps.split(",")):
        engine = MyanmarTTSEngine(settings.tts_model_path, steps=steps, cfg=settings.tts_cfg)
        engine.synthesize("မင်္ဂလာပါ။")  # warm-up
        for key, text in SENTENCES:
            started = time.perf_counter()
            audio = engine.synthesize(prepare_for_speech(text))
            cpu = time.perf_counter() - started
            seconds = audio.size / engine.sample_rate
            peak = float(abs(audio).max()) or 1.0
            name = f"{key}_steps{steps}.wav"
            (args.out / name).write_bytes(encode_wav(audio * (0.9 / peak), engine.sample_rate))
            rtf = cpu / seconds if seconds else 0
            lines.append(
                f"| {key} | {steps} | {seconds:.1f} | {cpu:.1f} | {rtf:.2f} | {name} | ___ |"
            )
            print(f"{key} steps={steps}: {seconds:.1f}s audio, {cpu:.1f}s CPU", file=sys.stderr)

    lines += ["", "## Sentences", ""]
    lines += [f"- **{key}**: {text}" for key, text in SENTENCES]
    report = args.out / "tts_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {report}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
