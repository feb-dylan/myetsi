import pytest

from app.utils.speech_text import (
    LETTER_NAMES,
    prepare_for_speech,
    speech_segments,
    split_into_segments,
)


def test_bracketed_english_is_removed_but_burmese_brackets_kept():
    text = "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း (Photosynthesis) နဲ့ (ဥပမာ) ပါ။"
    assert prepare_for_speech(text) == "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း နဲ့ (ဥပမာ) ပါ။"


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("DNA", "ဒီအန်အေ"),
        ("pH", "ပီအိတ်ချ်"),
        ("x", "အိတ်ခ်စ်"),
        ("5x", "ငါး အိတ်ခ်စ်"),
    ],
)
def test_short_latin_tokens_are_spelled(text, spoken):
    assert prepare_for_speech(text) == spoken


def test_long_english_words_are_transliterated_not_dropped():
    assert prepare_for_speech("Photosynthesis တန်ဖိုး") == "ဖိုတိုဆင်းသီးစစ် တန်ဖိုး"
    assert prepare_for_speech("oxygen") == "အောက်စီဂျင်"
    assert prepare_for_speech("computer") == "ကွန်ပျူတာ"
    # Established Burmese spellings, not phonetic guesses.
    assert prepare_for_speech("English") == "အင်္ဂလိပ်"
    assert prepare_for_speech("Burmese") == "ဗမာ"
    assert prepare_for_speech("Braille") == "ဘရိုင်း"
    # The Enter key is taught in Burmese as အန်းတား (user decision, 2026-12-10).
    assert prepare_for_speech("Enter") == "အန်းတား"
    assert prepare_for_speech("Enter ကို နှိပ်ပါ") == "အန်းတား ကို နှိပ်ပါ"
    # The Tab key likewise (user decision, 2026-12-12) — not spelled out letter by letter.
    assert prepare_for_speech("Tab") == "တက်ဘ်"
    assert prepare_for_speech("Tab ကို နှိပ်ပါ") == "တက်ဘ် ကို နှိပ်ပါ"
    # The Space bar likewise (user decision, 2026-12-12).
    assert prepare_for_speech("Space") == "စပေ့ဘား"
    assert prepare_for_speech("Space ကို နှိပ်ပါ") == "စပေ့ဘား ကို နှိပ်ပါ"
    # Shortcut keys are taught in Burmese (user decision, 2026-12-12).
    assert prepare_for_speech("Alt") == "အောတား"
    assert prepare_for_speech("Shift") == "ရှစ်"
    assert prepare_for_speech("Escape") == "အက်စ်ကိပ်"
    # Unknown words still come out as Burmese script, never dropped to silence.
    spoken = prepare_for_speech("tiger")
    assert spoken and all(ord(c) > 127 for c in spoken.replace(" ", ""))


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("၅ ခုအနက် ၁ ခု မှန်ပါသည်", "ငါး ခုအနက် တစ် ခု မှန်ပါသည်"),
        ("စာမျက်နှာ ၂၃", "စာမျက်နှာ နှစ်ဆယ့်သုံး"),
        ("115", "ရာ့ဆယ့်ငါး"),
        ("2026", "နှစ်ထောင့်နှစ်ဆယ့်ခြောက်"),
        ("1,000", "ထောင်"),
        ("3.14", "သုံး ဒဿမ တစ် လေး"),
        ("-5", "အနုတ် ငါး"),
        ("0", "သုည"),
    ],
)
def test_numbers_become_burmese_words(text, spoken):
    assert prepare_for_speech(text) == spoken


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("၂ + ၃ = ၅", "နှစ် အပေါင်း သုံး ညီမျှ ငါး"),
        ("၅ - ၂", "ငါး အနုတ် နှစ်"),
        ("၆ / ၂", "ခြောက် အစား နှစ်"),
        ("၂ * ၃", "နှစ် အမြှောက် သုံး"),
        ("၅၀%", "ငါးဆယ် ရာခိုင်နှုန်း"),
    ],
)
def test_maths_symbols_become_words(text, spoken):
    assert prepare_for_speech(text) == spoken


def test_hyphen_inside_a_word_is_not_minus():
    assert "အနုတ်" not in prepare_for_speech("ဓာတ်-ပေါင်း")


def test_every_letter_has_a_burmese_name():
    assert sorted(LETTER_NAMES) == list("abcdefghijklmnopqrstuvwxyz")
    assert all(name for name in LETTER_NAMES.values())


def test_splits_at_sentence_ends():
    text = "ပထမ စာကြောင်း ဖြစ်ပါတယ်။ ဒုတိယ စာကြောင်း ဖြစ်ပါတယ်။"
    assert split_into_segments(text) == ["ပထမ စာကြောင်း ဖြစ်ပါတယ်။", "ဒုတိယ စာကြောင်း ဖြစ်ပါတယ်။"]


def test_short_pieces_are_merged():
    text = "ဟုတ်ကဲ့။ ကောင်းပါတယ်။ ဒါက ပိုရှည်တဲ့ စာကြောင်း တစ်ကြောင်း ဖြစ်ပါတယ်။"
    segments = split_into_segments(text)
    assert segments[0].startswith("ဟုတ်ကဲ့။ ကောင်းပါတယ်။")
    assert len(segments) <= 2


def test_long_sentences_split_at_commas_then_spaces():
    clause = "စကားလုံး " * 30
    text = f"{clause}၊ {clause}။"
    segments = split_into_segments(text, max_chars=120)
    assert len(segments) > 2
    assert all(len(s) <= 120 for s in segments)
    assert "".join(segments).replace(" ", "") == text.replace(" ", "")


def test_segments_without_burmese_are_dropped():
    assert split_into_segments("123. !!!") == []


def test_speech_segments_end_to_end():
    answer = "ရေ (Water) ဆိုတာ H2O ဖြစ်ပါတယ်။\n\nဒါကြောင့် အရေးကြီးပါတယ်။"
    segments = speech_segments(answer)
    assert "Water" not in " ".join(segments)
    assert all(segments)
