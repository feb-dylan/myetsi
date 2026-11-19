import unicodedata

from app.utils.myanmar import join_syllables, segment_syllables

SYLLABLES = ["စစ်", "ကောင်", "စီ", "အ", "တွက်"]


def test_join_removes_spaces_between_myanmar_syllables():
    assert join_syllables(SYLLABLES) == "စစ်ကောင်စီအတွက်"


def test_join_keeps_space_between_latin_tokens_only():
    assert join_syllables(["Photo", "synthesis"]) == "Photo synthesis"
    assert join_syllables(["DNA", "ဆို", "တာ"]) == "DNAဆိုတာ"


def test_join_skips_empty_tokens_and_normalizes_nfc():
    result = join_syllables(["", " ", "စီ"])
    assert result == "စီ"
    assert unicodedata.is_normalized("NFC", result)


def test_segment_round_trips_model_syllables():
    assert segment_syllables("စစ်ကောင်စီအတွက်") == SYLLABLES


def test_segment_handles_stacked_consonants_and_medials():
    # မန္တလေး: the stacked တ (after virama) stays in the first syllable.
    assert segment_syllables("မန္တလေး") == ["မန္တ", "လေး"]
    assert segment_syllables("ကျောင်းသား") == ["ကျောင်း", "သား"]


def test_segment_splits_digits_and_punctuation():
    assert segment_syllables("၁၀ နှစ်။") == ["၁", "၀", "နှစ်", "။"]
