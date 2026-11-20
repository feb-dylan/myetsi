"""Turn a tutor answer into text the Burmese TTS model can say, split into short segments.

MyanmarTTS only knows Myanmar script, digits and basic punctuation (98 symbols); anything
else is silently dropped by its text frontend. So, before synthesis:
- English terms in brackets, e.g. "(Photosynthesis)", are removed: the Burmese word before
  them is what the student hears. The on-screen answer keeps them.
- Short Latin tokens (x, pH, DNA) are spelled with Burmese letter names.
- Longer English words cannot be pronounced and are removed (a known limitation; the
  tutor prompt asks for Burmese-script terms so this is rare).
- Maths symbols are read as Burmese words.

Segments are short (about one sentence) so the first one can be synthesized and played
while the rest are still being generated.
"""

import re
import unicodedata

from app.utils.myanmar import is_myanmar_char

# Burmese names of English letters, as commonly read aloud in Myanmar classrooms.
# Needs native-speaker review.
LETTER_NAMES = {
    "a": "အေ",
    "b": "ဘီ",
    "c": "စီ",
    "d": "ဒီ",
    "e": "အီး",
    "f": "အက်ဖ်",
    "g": "ဂျီ",
    "h": "အိတ်ချ်",
    "i": "အိုင်",
    "j": "ဂျေ",
    "k": "ကေ",
    "l": "အယ်လ်",
    "m": "အမ်",
    "n": "အန်",
    "o": "အို",
    "p": "ပီ",
    "q": "ကျူ",
    "r": "အာ",
    "s": "အက်စ်",
    "t": "တီ",
    "u": "ယူ",
    "v": "ဗွီ",
    "w": "ဒဗလျူ",
    "x": "အိတ်ခ်စ်",
    "y": "ဝိုင်",
    "z": "ဇက်",
}

SYMBOL_WORDS = {
    "+": "အပေါင်း",
    "=": "ညီမျှ",
    "×": "အမြှောက်",
    "÷": "အစား",
    "%": "ရာခိုင်နှုန်း",
    "²": "နှစ်ထပ်",
    "³": "သုံးထပ်",
    "√": "နှစ်ထပ်ကိန်းရင်း",
    ">": "ကြီးသည်",
    "<": "ငယ်သည်",
}

MAX_SEGMENT_CHARS = 120
MIN_SEGMENT_CHARS = 20

_BRACKETED = re.compile(r"[\(\[]([^\)\]]*)[\)\]]")
_LATIN_TOKEN = re.compile(r"[A-Za-z]+")
_SPACED_MINUS = re.compile(r"(?<=\s)[-−](?=\s)")
_SPACED_SLASH = re.compile(r"\s/\s")
_STAR = re.compile(r"(?<=[\w\s])\*(?=[\w\s])")
_SPACES = re.compile(r"[ \t]+")
_SENTENCE_END = re.compile(r"(?<=[။?!])\s*|\n+")
_SOFT_BREAK = re.compile(r"(?<=[၊,;:])\s*")


def _has_myanmar(text: str) -> bool:
    return any(is_myanmar_char(ch) for ch in text)


def _spell_latin(match: re.Match[str]) -> str:
    token = match.group(0)
    # Short tokens and acronyms are spelled out (x, pH, DNA, RNA). Longer English words
    # cannot be pronounced by the model and are dropped.
    if len(token) <= 3 or (token.isupper() and len(token) <= 5):
        return " " + "".join(LETTER_NAMES[ch.lower()] for ch in token) + " "
    return " "


def prepare_for_speech(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _BRACKETED.sub(lambda m: m.group(0) if _has_myanmar(m.group(1)) else " ", text)
    text = _SPACED_MINUS.sub(" အနုတ် ", text)
    text = _SPACED_SLASH.sub(" အစား ", text)
    text = _STAR.sub(" အမြှောက် ", text)
    for symbol, word in SYMBOL_WORDS.items():
        text = text.replace(symbol, f" {word} ")
    text = _LATIN_TOKEN.sub(_spell_latin, text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _split_long(segment: str, max_chars: int) -> list[str]:
    if len(segment) <= max_chars:
        return [segment]
    parts: list[str] = []
    current = ""
    for piece in _SOFT_BREAK.split(segment):
        for word in piece.split(" ") if len(piece) > max_chars else [piece]:
            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) > max_chars and current:
                parts.append(current)
                current = word
            else:
                current = candidate
    if current:
        parts.append(current)
    return parts


def split_into_segments(
    text: str, max_chars: int = MAX_SEGMENT_CHARS, min_chars: int = MIN_SEGMENT_CHARS
) -> list[str]:
    """Split speech text at sentence ends; long sentences at commas, then spaces.

    Very short pieces are merged with the next one, so the voice does not stop after every
    few words. Pieces without any Burmese text are dropped.
    """
    sentences = [s.strip() for s in _SENTENCE_END.split(text) if s and s.strip()]
    pieces = [p for s in sentences for p in _split_long(s, max_chars)]
    segments: list[str] = []
    pending = ""
    for piece in pieces:
        pending = f"{pending} {piece}".strip() if pending else piece
        if len(pending) >= min_chars:
            segments.append(pending)
            pending = ""
    if pending:
        if segments and len(segments[-1]) + len(pending) + 1 <= max_chars:
            segments[-1] = f"{segments[-1]} {pending}"
        else:
            segments.append(pending)
    return [s for s in segments if _has_myanmar(s)]


def speech_segments(answer: str) -> list[str]:
    return split_into_segments(prepare_for_speech(answer))
