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
        ("5x", "5 အိတ်ခ်စ်"),
    ],
)
def test_short_latin_tokens_are_spelled(text, spoken):
    assert prepare_for_speech(text) == spoken


def test_long_english_words_are_dropped():
    assert prepare_for_speech("sine တန်ဖိုး Photosynthesis") == "တန်ဖိုး"


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("၂ + ၃ = ၅", "၂ အပေါင်း ၃ ညီမျှ ၅"),
        ("၅ - ၂", "၅ အနုတ် ၂"),
        ("၆ / ၂", "၆ အစား ၂"),
        ("၂ * ၃", "၂ အမြှောက် ၃"),
        ("၅၀%", "၅၀ ရာခိုင်နှုန်း"),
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
