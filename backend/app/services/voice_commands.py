"""Deterministic voice command matching for Burmese and English speech.

Commands are matched locally with zero AI quota cost using normalized phrases,
Burmese syllable tokens, and light fuzzy matching to tolerate minor ASR errors.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from app.utils.myanmar import segment_syllables

CommandAction = Literal[
    "navigate",
    "subject",
    "mode",
    "language",
    "study_action",
    "playback",
]


@dataclass(frozen=True)
class VoiceCommand:
    action: CommandAction
    target: str
    transcript: str
    confidence: float


@dataclass(frozen=True)
class _CommandPattern:
    action: CommandAction
    target: str
    phrases_my: tuple[str, ...]
    phrases_en: tuple[str, ...]


# Order matters: more specific commands come before general navigation ones.
_COMMANDS: tuple[_CommandPattern, ...] = (
    # Subjects
    _CommandPattern(
        "subject",
        "biology",
        ("ဇီဝဗေဒ", "ဇီဝ", "ဇီဝဗေဒဘာသာ"),
        ("biology", "bio"),
    ),
    _CommandPattern(
        "subject",
        "physics",
        ("ရူပဗေဒ", "ရူပ"),
        ("physics",),
    ),
    _CommandPattern(
        "subject",
        "chemistry",
        ("ဓာတုဗေဒ", "ဓာတု"),
        ("chemistry", "chem"),
    ),
    _CommandPattern(
        "subject",
        "mathematics",
        ("သင်္ချာ", "သချာ"),
        ("mathematics", "math", "maths"),
    ),
    _CommandPattern(
        "subject",
        "myanmar",
        ("မြန်မာစာ", "မြန်မာဘာသာ"),
        ("myanmar subject", "burmese subject"),
    ),
    _CommandPattern(
        "subject",
        "english",
        ("အင်္ဂလိပ်စာ", "အင်္ဂလိပ်ဘာသာ"),
        ("english subject",),
    ),
    # Study actions (summarize / quiz)
    _CommandPattern(
        "study_action",
        "summarize",
        ("အနှစ်ချုပ်", "အကျဉ်းချုပ်", "သင်ခန်းစာအနှစ်ချုပ်"),
        ("summarize", "summary", "summaries", "read summary"),
    ),
    _CommandPattern(
        "study_action",
        "quiz",
        ("စာမေးပွဲ", "မေးခွန်းဖြေ", "ဉာဏ်စမ်း"),
        ("quiz", "start quiz", "take quiz", "test me"),
    ),
    # Modes & language switches
    _CommandPattern(
        "mode",
        "free",
        ("အထွေထွေ", "ဗဟုသုတ", "အထွေထွေဗဟုသုတ"),
        ("free mode", "general knowledge", "ask anything"),
    ),
    _CommandPattern(
        "mode",
        "book",
        ("ဖတ်စာအုပ်", "စာအုပ်ထဲက", "စာအုပ်မှ"),
        ("book mode", "textbook mode", "from textbook"),
    ),
    _CommandPattern(
        "language",
        "en",
        ("အင်္ဂလိပ်လို", "အင်္ဂလိပ်ဘာသာစကား"),
        ("switch to english", "english language", "speak english"),
    ),
    _CommandPattern(
        "language",
        "my",
        ("မြန်မာလို", "မြန်မာဘာသာစကား"),
        ("switch to burmese", "switch to myanmar", "burmese language", "speak burmese"),
    ),
    # Playback & session controls
    _CommandPattern(
        "playback",
        "new_conversation",
        ("စကားဝိုင်းအသစ်", "အသစ်စ", "အသစ်"),
        ("new conversation", "start over", "reset conversation", "clear chat"),
    ),
    _CommandPattern(
        "playback",
        "replay",
        ("အစမှ", "ပြန်ဖွင့်", "ထပ်ဖွင့်", "ပြန်ပြော"),
        ("replay", "repeat", "play again", "from start"),
    ),
    _CommandPattern(
        "playback",
        "pause",
        ("ခဏရပ်", "ခဏနား"),
        ("pause",),
    ),
    _CommandPattern(
        "playback",
        "resume",
        ("ဆက်ဖွင့်", "ဆက်လက်"),
        ("resume", "continue", "continue playing"),
    ),
    _CommandPattern(
        "playback",
        "next",
        ("နောက်တစ်ခု", "နောက်မေးခွန်း"),
        ("next", "next question"),
    ),
    _CommandPattern(
        "playback",
        "restart",
        ("ပြန်စပါ", "တစ်ဖန်ပြန်စပါ"),
        ("restart", "restart quiz", "try again"),
    ),
    _CommandPattern(
        "playback",
        "exit",
        ("ထွက်ပါ", "ထွက်ခွာပါ"),
        ("exit", "exit quiz", "quit"),
    ),
    _CommandPattern(
        "playback",
        "read_again",
        ("ထပ်ဖတ်ပါ", "ပြန်ဖတ်ပါ"),
        ("read again", "read the question again"),
    ),
    _CommandPattern(
        "playback",
        "save_settings",
        ("ဆက်တင်သိမ်း", "ပရိုဖိုင်သိမ်း"),
        ("save settings", "save profile"),
    ),
    _CommandPattern(
        "playback",
        "stop",
        ("ရပ်", "ပိတ်", "တော်ပြီ"),
        ("stop", "cancel"),
    ),
    _CommandPattern(
        "playback",
        "braille",
        ("မျက်မမြင်စာ", "ဘရေး", "ဘရေ"),
        ("braille", "download braille", "export braille"),
    ),
    _CommandPattern(
        "playback",
        "help",
        ("အကူအညီ", "ဘာတွေပြောလို့ရလဲ", "လမ်းညွှန်"),
        ("help", "commands", "voice commands"),
    ),
    _CommandPattern(
        "playback",
        "logout",
        ("အကောင့်မှ ထွက်ရန်", "အကောင့်ထွက်"),
        ("log out", "sign out", "leave account"),
    ),
    _CommandPattern(
        "playback",
        "photo_page",
        ("ဓာတ်ပုံ", "စာမျက်နှာပုံ"),
        ("photo", "camera", "take a photo"),
    ),
    # Navigation
    _CommandPattern(
        "navigate",
        "/learn",
        ("အသံဖြင့်လေ့လာ", "လေ့လာရန်", "မေးခွန်းမေး", "ဆရာ"),
        ("learn", "learning", "tutor", "voice learning", "ask tutor"),
    ),
    _CommandPattern(
        "navigate",
        "/study",
        ("စာကြည့်", "လေ့ကျင့်"),
        ("study", "study page"),
    ),
    _CommandPattern(
        "navigate",
        "/history",
        ("မှတ်တမ်း", "လေ့လာမှုမှတ်တမ်း", "သိမ်းထားတာ"),
        ("history", "my history", "saved history"),
    ),
    _CommandPattern(
        "navigate",
        "/settings",
        ("ဆက်တင်", "ပြင်ဆင်"),
        ("settings", "preferences"),
    ),
    _CommandPattern(
        "navigate",
        "/library",
        ("စာအုပ်တိုက်",),
        ("library",),
    ),
    _CommandPattern(
        "navigate",
        "/",
        ("ပင်မ", "ပင်မစာမျက်နှာ", "အိမ်", "ရှေ့စာမျက်နှာ"),
        ("home", "home page", "main page"),
    ),
)

_EN_FILLER = re.compile(
    r"\b(please|can you|could you|open|go to|show|start|take|read|tell me|switch to)\b"
)
_MY_FILLER = re.compile(r"သို့|သွားပါ|သွားမယ်|သွား|ပေးပါ|ပေး|လုပ်ပါ|လုပ်|ပါ|[။၊\s]")
_EN_WORD = re.compile(r"[a-z0-9]+")


def _clean_my(text: str) -> str:
    return _MY_FILLER.sub("", text)


def _my_syllables(text: str) -> list[str]:
    return [s for s in segment_syllables(text) if s.strip() and s not in "။၊"]


def _best_my_score(cleaned: str, syllables: list[str], phrase: str) -> float:
    if not cleaned:
        return 0.0
    if phrase == cleaned:
        return 1.0
    if phrase in cleaned:
        coverage = min(1.0, len(phrase) / max(1, len(cleaned)))
        if coverage >= 0.45:
            return 0.85 + 0.14 * coverage
        return 0.50 + 0.30 * coverage
    p_syllables = _my_syllables(phrase)
    if p_syllables and syllables and len(syllables) <= 2 * len(set(p_syllables)) + 1:
        overlap = len(set(p_syllables) & set(syllables)) / len(set(p_syllables))
        if overlap >= 0.75:
            return 0.75 + 0.1 * overlap
    return SequenceMatcher(None, cleaned, phrase).ratio()


def _best_en_score(lowered: str, words: list[str], phrase: str) -> float:
    if not lowered:
        return 0.0
    if lowered == phrase:
        return 1.0
    phrase_words = phrase.split()
    if len(phrase_words) == 1:
        if phrase in words:
            if len(words) <= 2:
                return 0.95
            if len(words) <= 3:
                return 0.82
            return 0.55
    elif phrase in lowered:
        coverage = min(1.0, len(phrase) / max(1, len(lowered)))
        if coverage >= 0.45:
            return 0.92
        return 0.55 + 0.25 * coverage
    return SequenceMatcher(None, lowered, phrase).ratio() * 0.9


def match_voice_command(text: str) -> VoiceCommand | None:
    """Match a spoken or typed command transcript to a known system command."""
    normalized = unicodedata.normalize("NFC", text).strip()
    if not normalized:
        return None

    raw_my = re.sub(r"[\s။၊]+", "", normalized)
    cleaned_my = _clean_my(normalized)
    syllables = _my_syllables(cleaned_my or raw_my)
    lowered = " ".join(_EN_WORD.findall(normalized.lower()))
    cleaned_en = " ".join(_EN_FILLER.sub(" ", lowered).split())
    en_words = (cleaned_en or lowered).split()

    best: VoiceCommand | None = None
    for cmd in _COMMANDS:
        score = 0.0
        for phrase in cmd.phrases_my:
            score = max(
                score,
                _best_my_score(raw_my, syllables, phrase),
                _best_my_score(cleaned_my, syllables, phrase),
            )
        for phrase in cmd.phrases_en:
            score = max(
                score,
                _best_en_score(lowered, lowered.split(), phrase),
                _best_en_score(cleaned_en, en_words, phrase),
            )
        if score >= 0.72 and (best is None or score > best.confidence):
            best = VoiceCommand(
                action=cmd.action,
                target=cmd.target,
                transcript=normalized,
                confidence=round(score, 3),
            )
    return best
