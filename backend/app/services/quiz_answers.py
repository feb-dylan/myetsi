"""Understand a quiz answer that was spoken or typed: which of the 4 options was chosen?

Students may say the letter ("B", "bee", "option C"; Burmese က ခ ဂ ဃ, often said as
"ကကြီး", "ခခွေး", "ဂငယ်", "ဃကြီး"), the number ("two", "the second one", ၂, "နှစ်",
"ဒုတိယ") or the words of the answer itself. Speech recognition makes mistakes, so when the
answer is not clear this returns None and the app asks again instead of marking it wrong.
"""

import re
import unicodedata
from collections.abc import Callable
from difflib import SequenceMatcher

from app.utils.myanmar import segment_syllables

_EN_CHOICES: dict[str, int] = {
    **dict.fromkeys(["a", "ay", "eh", "1", "one", "first", "won"], 0),
    **dict.fromkeys(["b", "be", "bee", "2", "two", "second", "to", "too"], 1),
    **dict.fromkeys(["c", "see", "sea", "si", "3", "three", "third"], 2),
    **dict.fromkeys(["d", "dee", "de", "4", "four", "fourth", "for", "fore"], 3),
}
_EN_FILLER = frozenset(
    "the answer is option letter number choice i think it its it's my choose pick "
    "say select one's".split()
)

# Burmese letters and how they are said, digits, number words and ordinals.
_MY_CHOICES: tuple[tuple[int, tuple[str, ...]], ...] = (
    (0, ("ကကြီး", "က", "၁", "1", "တစ်", "ပထမ")),
    (1, ("ခခွေး", "ခ", "၂", "2", "နှစ်", "ဒုတိယ")),
    (2, ("ဂငယ်", "ဂ", "၃", "3", "သုံး", "တတိယ")),
    (3, ("ဃကြီး", "ဃ", "၄", "4", "လေး", "စတုတ္ထ")),
)
# Words around the choice ("the answer is ...", "I choose ..."). Not the particle က: it is
# also the first letter, handled separately below.
_MY_FILLER = re.compile(r"အဖြေ|နံပါတ်|ရွေးချယ်|ရွေး|ပါတယ်|ပါ|ဖြစ်|သည်|လို့|ထင်|တယ်|ကို|ဟာ|[။၊\s]")

_EN_WORD = re.compile(r"[a-z0-9']+")


def _option_match(text: str, options: list[str], tokens: Callable[[str], list[str]]) -> int | None:
    """The option whose words best match the answer, if clearly better than the others."""
    said = tokens(text)
    if not said:
        return None
    scores = []
    for option in options:
        words = tokens(option)
        if not words:
            scores.append(0.0)
            continue
        overlap = len(set(said) & set(words)) / len(set(words))
        ratio = SequenceMatcher(None, " ".join(said), " ".join(words)).ratio()
        scores.append(max(overlap, ratio))
    best = max(range(len(options)), key=lambda i: scores[i])
    others = [s for i, s in enumerate(scores) if i != best]
    if scores[best] >= 0.6 and scores[best] - max(others, default=0.0) >= 0.2:
        return best
    return None


def _english_tokens(text: str) -> list[str]:
    return _EN_WORD.findall(text.lower())


def _understand_english(text: str, options: list[str]) -> int | None:
    words = [w for w in _english_tokens(text) if w not in _EN_FILLER]
    if len(words) > 1:  # "the second one": "one" is a filler word here, not answer A
        words = [w for w in words if w != "one"]
    if len(words) == 1 and words[0] in _EN_CHOICES:
        return _EN_CHOICES[words[0]]
    if len(words) <= 2:
        hits = {_EN_CHOICES[w] for w in words if w in _EN_CHOICES}
        if len(hits) == 1:
            return hits.pop()
    return _option_match(text, options, _english_tokens)


def _burmese_tokens(text: str) -> list[str]:
    return [s for s in segment_syllables(text) if s.strip() and s not in "။၊"]


def _understand_burmese(text: str, options: list[str]) -> int | None:
    core = _MY_FILLER.sub("", text)
    # "အဖြေက ခ" leaves "ကခ": the particle က before the choice is dropped.
    candidates = [core, core[1:]] if core.startswith("က") and len(core) > 1 else [core]
    for candidate in candidates:
        for index, words in _MY_CHOICES:
            if candidate in words:
                return index
    # A bare letter often comes back with a vowel tacked on ("ကာ" for က): accept a
    # clearly-best fuzzy match against the bare letters only.
    if len(_burmese_tokens(core)) == 1:
        letters = ["က", "ခ", "ဂ", "ဃ"]
        scores = [SequenceMatcher(None, core, letter).ratio() for letter in letters]
        best = max(range(4), key=lambda i: scores[i])
        others = [s for i, s in enumerate(scores) if i != best]
        if scores[best] >= 0.6 and scores[best] - max(others, default=0.0) >= 0.3:
            return best
    return _option_match(text, options, _burmese_tokens)


def understand_answer(text: str, options: list[str], language: str) -> int | None:
    """0-3 for the chosen option, or None when the answer is not clear."""
    text = unicodedata.normalize("NFC", text).strip()
    if not text or len(options) != 4:
        return None
    if language == "en":
        return _understand_english(text, options)
    return _understand_burmese(text, options)
