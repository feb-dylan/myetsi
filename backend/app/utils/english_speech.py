"""Prepare English answer text for the English voice (Piper).

Piper reads ordinary English well, so this only removes what would be read aloud as noise
(Markdown symbols left by the model) and says a few symbols as words. Long answers are
split into short segments, like Burmese answers (app.utils.speech_text), so the first
sentence can play while the rest is still being made.
"""

import re
import unicodedata

MAX_SEGMENT_CHARS = 220
MIN_SEGMENT_CHARS = 25

_MARKUP = re.compile(r"[*_`#|~^<>\[\]{}]")
_SPACES = re.compile(r"[ \t]+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_SOFT_BREAK = re.compile(r"(?<=[,;:])\s+")
_SYMBOLS = (
    (re.compile(r"\s=\s"), " equals "),
    (re.compile(r"\s\+\s"), " plus "),
    (re.compile(r"\s[-−]\s"), ", "),
    (re.compile(r"%"), " percent"),
    (re.compile(r"&"), " and "),
)


def prepare_english_for_speech(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    for pattern, words in _SYMBOLS:
        text = pattern.sub(words, text)
    text = _MARKUP.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def _split_long(segment: str, max_chars: int) -> list[str]:
    if len(segment) <= max_chars:
        return [segment]
    out: list[str] = []
    current = ""
    for piece in _SOFT_BREAK.split(segment):
        while len(piece) > max_chars:  # no commas: cut at the last space
            cut = piece.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            out.append(piece[:cut].strip())
            piece = piece[cut:].strip()
        if current and len(current) + len(piece) + 1 > max_chars:
            out.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        out.append(current)
    return out


def english_segments(
    text: str, max_chars: int = MAX_SEGMENT_CHARS, min_chars: int = MIN_SEGMENT_CHARS
) -> list[str]:
    """Split at sentence ends; long sentences at commas, then spaces; merge tiny pieces."""
    pieces: list[str] = []
    for sentence in _SENTENCE_END.split(prepare_english_for_speech_keep_lines(text)):
        sentence = sentence.strip()
        if sentence:
            pieces.extend(_split_long(sentence, max_chars))
    merged: list[str] = []
    for piece in pieces:
        if merged and (len(piece) < min_chars or len(merged[-1]) < min_chars):
            if len(merged[-1]) + len(piece) + 1 <= max_chars:
                merged[-1] = f"{merged[-1]} {piece}"
                continue
        merged.append(piece)
    return [m for m in merged if any(ch.isalnum() for ch in m)]


def prepare_english_for_speech_keep_lines(text: str) -> str:
    """Like prepare_english_for_speech, but keeps line breaks (they end sentences)."""
    return "\n".join(prepare_english_for_speech(line) for line in text.split("\n"))
