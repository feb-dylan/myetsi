"""Myanmar (Burmese) Unicode text helpers."""

import re
import unicodedata

_MYANMAR_RANGES = (("က", "႟"), ("ꩠ", "ꩿ"), ("ꧠ", "꧿"))


def is_myanmar_char(ch: str) -> bool:
    return any(lo <= ch <= hi for lo, hi in _MYANMAR_RANGES)


def join_syllables(tokens: list[str]) -> str:
    """Join ASR syllable tokens into running text.

    Burmese is written without spaces between syllables, so Myanmar tokens are joined
    directly. A space is kept only between two non-Myanmar tokens (e.g. digits or Latin),
    which the current model never emits but other engines may.
    """
    out = ""
    for token in (t.strip() for t in tokens):
        if not token:
            continue
        if out and not is_myanmar_char(out[-1]) and not is_myanmar_char(token[0]):
            out += " "
        out += token
    return unicodedata.normalize("NFC", out)


# Syllable segmentation using the standard rule-based approach for Myanmar script
# (as in the widely used "sylbreak" method): a new syllable starts at a consonant that is
# not preceded by virama (stacked) and not followed by asat/virama, or at an independent
# vowel, digit, punctuation mark or Latin character.
_CONSONANTS = "က-အ"
_ASAT = "်"
_VIRAMA = "္"
_STANDALONE = "ဣ-ဧဩဪဿ၀-၏"
_BREAK = re.compile(
    rf"((?<!{_VIRAMA})[{_CONSONANTS}](?![{_ASAT}{_VIRAMA}])|[A-Za-z0-9{_STANDALONE}])"
)


def segment_syllables(text: str) -> list[str]:
    """Split Myanmar text into syllables (used to score ASR output: syllable error rate)."""
    text = unicodedata.normalize("NFC", text)
    return _BREAK.sub(r" \1", text).split()
