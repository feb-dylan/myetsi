"""Phase 8.3 evaluation helpers: answer checks and audio changes for ASR robustness."""

import numpy as np
import pytest

from scripts.evaluate_asr_robustness import add_noise, change_speed, change_volume, phone_band
from scripts.evaluate_burmese import QUESTIONS, check_answer, dropped_words, load_questions

GOOD = "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းသည် အပင်များ အစာ ထုတ်လုပ်ခြင်း ဖြစ်ပါသည်။"


def test_a_good_answer_passes_every_check():
    assert all(check_answer(GOOD).values()), check_answer(GOOD)


@pytest.mark.parametrize(
    ("answer", "failed"),
    [
        ("**အလင်း** ဖြစ်ပါသည်။", "no_markup"),
        ("$x^2$ ဖြစ်ပါသည်။", "no_markup"),
        ("- အချက် တစ်\n- အချက် နှစ်။", "no_markup"),
        ("Photosynthesis is how plants make food.", "burmese"),
        ("အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်းသည် အပင်များ", "complete"),
        # Marks in non-canonical order (asat U+103A before dot below U+1037): not NFC.
        ("ကို့် ဖြစ်ပါသည်။", "unicode_nfc"),
        # Zawgyi-encoded text (from Google myanmar-tools' examples).
        ("ျမန္မာ စာ ဖတ္ပါသည္။ ေက်ာင္းသား ေတြ ေမးခြန္း ေမးၾကသည္။", "not_zawgyi"),
        ("Photosynthesis ကို သုံးပြီး အပင်များ အစာ ချက်ပါသည်။", "nothing_dropped"),
        ("(Photosynthesis)", "speakable"),
    ],
)
def test_problems_are_caught(answer, failed):
    assert check_answer(answer)[failed] is False


def test_bracketed_english_and_acronyms_are_not_counted_as_dropped():
    answer = "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း (Photosynthesis) တွင် DNA နှင့် pH ပါဝင်ပါသည်။"
    assert dropped_words(answer) == []
    assert dropped_words("Chlorophyll ပါဝင်သည်။") == ["Chlorophyll"]


def test_question_set_covers_the_plan_categories():
    categories = {item.category for item in load_questions(QUESTIONS)}
    assert {"terminology", "numbers", "maths", "long", "english_terms", "unknown"} <= categories


def test_noise_is_mixed_at_the_requested_level():
    rng = np.random.default_rng(1)
    t = np.arange(16_000) / 16_000
    speech = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    for snr in (20, 10, 5):
        noisy = add_noise(speech, snr, rng)
        noise = noisy - speech
        measured = 10 * np.log10(np.mean(speech**2) / np.mean(noise**2))
        assert measured == pytest.approx(snr, abs=0.3)


def test_recorded_noise_is_looped_to_length():
    rng = np.random.default_rng(1)
    speech = np.ones(10_000, dtype=np.float32) * 0.1
    noisy = add_noise(speech, 10, rng, noise=np.random.default_rng(2).standard_normal(3_000))
    assert noisy.shape == speech.shape


def test_speed_volume_and_phone_band():
    samples = np.random.default_rng(3).standard_normal(16_000).astype(np.float32)
    assert change_speed(samples, 1.15).size == round(16_000 / 1.15)
    assert change_speed(samples, 0.85).size == round(16_000 / 0.85)
    assert np.abs(change_volume(samples, -20)).max() == pytest.approx(
        np.abs(samples).max() / 10, rel=1e-5
    )
    t = np.arange(16_000) / 16_000
    hum = np.sin(2 * np.pi * 100 * t).astype(np.float32)  # below 300 Hz: removed
    voice = np.sin(2 * np.pi * 1000 * t).astype(np.float32)  # kept
    assert np.abs(phone_band(hum)).max() < 0.01
    assert np.abs(phone_band(voice)).max() == pytest.approx(1.0, abs=0.01)
