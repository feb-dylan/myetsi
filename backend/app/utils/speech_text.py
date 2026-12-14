"""Turn a tutor answer into text the Burmese TTS model can say, split into short segments.

MyanmarTTS only knows Myanmar script, digits and basic punctuation (98 symbols); anything
else is silently dropped by its text frontend. So, before synthesis:
- English terms in brackets, e.g. "(Photosynthesis)", are removed: the Burmese word before
  them is what the student hears. The on-screen answer keeps them.
- Short Latin tokens (x, pH, DNA) are spelled with Burmese letter names.
- Longer English words are transliterated into Burmese script (common loanwords use a
  dictionary; the rest use phonetic rules) so the voice can say them approximately
  instead of dropping them. Needs native-speaker review.
- Numbers (ASCII or Myanmar digits) are read as Burmese number words: the digit glyphs
  themselves are missed by the model inside Burmese sentences ("၅ ခုအနက် ၁ ခု" was
  spoken without the numbers).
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

# --- Numbers as Burmese words (digits are missed by the model mid-sentence) -----------------
_DIGIT_WORDS = {
    0: "သုည",
    1: "တစ်",
    2: "နှစ်",
    3: "သုံး",
    4: "လေး",
    5: "ငါး",
    6: "ခြောက်",
    7: "ခုနစ်",
    8: "ရှစ်",
    9: "ကိုး",
}
# (place value, word, sandhi word used when a remainder follows)
_PLACES = [
    (100_000, "သိန်း", "သိန်း"),
    (10_000, "သောင်း", "သောင်း"),
    (1_000, "ထောင်", "ထောင့်"),
    (100, "ရာ", "ရာ့"),
    (10, "ဆယ်", "ဆယ့်"),
]
_MY_DIGIT_TO_ASCII = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")
_NUMBER_TOKEN = re.compile(
    r"(?<![0-9A-Za-z.])(-)?([0-9၀-၉]{1,3}(?:,[0-9၀-၉]{3})+(?:\.[0-9၀-၉]+)?|[0-9၀-၉]+(?:\.[0-9၀-၉]+)?)"
)
_DIGIT_SLASH = re.compile(r"([0-9၀-၉])\s*/\s*([0-9၀-၉])")


def burmese_number_words(value: int) -> str:
    """Spoken Burmese for a non-negative integer. Needs native-speaker review."""
    if value == 0:
        return _DIGIT_WORDS[0]
    if value < 10:
        return _DIGIT_WORDS[value]
    for place, name, marked in _PLACES:
        count, rest = divmod(value, place)
        if count:
            prefix = burmese_number_words(count) if count > 1 else ""
            word = marked if rest else name
            return f"{prefix}{word}{burmese_number_words(rest) if rest else ''}"
    return _DIGIT_WORDS[value]  # pragma: no cover - unreachable (value < 10 handled above)


def _number_replacement(match: re.Match[str]) -> str:
    minus, token = match.groups()
    token = token.translate(_MY_DIGIT_TO_ASCII).replace(",", "")
    if "." in token:
        whole, fraction = token.split(".", 1)
        spoken = (
            burmese_number_words(int(whole))
            + " ဒဿမ "
            + " ".join(_DIGIT_WORDS[int(d)] for d in fraction)
        )
    else:
        spoken = burmese_number_words(int(token))
    return f"အနုတ် {spoken}" if minus else spoken


# --- English words transliterated into Burmese script ---------------------------------------
# Common loanwords as Burmese textbooks spell them; anything else goes through the
# phonetic rules in transliterate_english(). Needs native-speaker review.
ENGLISH_LOANWORDS = {
    "photosynthesis": "ဖိုတိုဆင်းသီးစစ်",
    "oxygen": "အောက်စီဂျင်",
    "carbon": "ကာဘွန်",
    "dioxide": "ဒိုင်အောက်ဆိုဒ်",
    "hydrogen": "ဟိုက်ဒရိုဂျင်",
    "nitrogen": "နိုက်ထရိုဂျင်",
    "glucose": "ဂလူးကို့စ်",
    "protein": "ပရိုတင်း",
    "vitamin": "ဗီတာမင်",
    "hormone": "ဟော်မုန်း",
    "enzyme": "အင်ဇိုင်း",
    "gene": "ဂျင်း",
    "chromosome": "ခရိုမိုဇုန်း",
    "atom": "အက်တမ်",
    "molecule": "မော်လီကျူး",
    "cell": "ဆဲလ်",
    "nucleus": "နူကလိယတ်",
    "cytoplasm": "ဆိုင်တိုပလပ်ဇမ်",
    "bacteria": "ဘက်တီးရီးယား",
    "virus": "ဗိုင်းရပ်စ်",
    "calcium": "ကယ်လ်စီယမ်",
    "potassium": "ပိုတက်စီယမ်",
    "sodium": "ဆိုဒီယမ်",
    "sulfur": "ဆာလ်ဖာ",
    "sulphur": "ဆာလ်ဖာ",
    "chlorine": "ကလိုရင်း",
    "ozone": "အိုဇုန်း",
    "plastic": "ပလတ်စတစ်",
    "rubber": "ရာဘာ",
    "acid": "အက်ဆစ်",
    "ammonia": "အမွန်နီးယား",
    "methane": "မီသိန်း",
    "ethanol": "အီသနော",
    "computer": "ကွန်ပျူတာ",
    "internet": "အင်တာနက်",
    "mobile": "မိုဘိုင်း",
    "camera": "ကင်မရာ",
    "battery": "ဘက်ထရီ",
    "vaccine": "ဗက်ဆင်း",
    "metal": "မီတယ်",
    "alloy": "အယ်လွိုင်း",
    # Everyday/app loanwords, as Burmese speakers actually say them (needs native review).
    "english": "အင်္ဂလိပ်",
    "burmese": "ဗမာ",
    "myanmar": "မြန်မာ",
    "braille": "ဘရိုင်း",
    "settings": "ဆက်တင်",
    "screen": "စခရင်",
    "reader": "ရီဒါ",
    "quiz": "ကွိစ်",
    "photo": "ဓာတ်ပုံ",
    # The Enter key's Burmese name, as students are taught it (user decision, 2026-12-10).
    # The Burmese UI strings use it too, instead of the Latin word "Enter".
    "enter": "အန်းတား",
    # The Tab key likewise (user decision, 2026-12-12).
    "tab": "တက်ဘ်",
    # The Space bar likewise (user decision, 2026-12-12).
    "space": "စပေ့ဘား",
    # Shortcut keys, as spoken (user decision, 2026-12-12): Alt+Shift+R is taught as
    # "အောတား ပလပ် ရှစ် ပလပ် အာ" in the Burmese UI and guidance.
    "alt": "အောတား",
    "shift": "ရှစ်",
    "escape": "အက်စ်ကိပ်",
}

_CONSONANTS = {
    "b": "ဘ",
    "d": "ဒ",
    "f": "ဖ",
    "g": "ဂ",
    "h": "ဟ",
    "j": "ဂျ",
    "k": "က",
    "l": "လ",
    "m": "မ",
    "n": "န",
    "p": "ပ",
    "q": "က",
    "r": "ရ",
    "s": "စ",
    "t": "တ",
    "v": "ဗ",
    "w": "ဝ",
    "y": "ယ",
    "z": "ဇ",
}
_CODAS = {
    "b": "ဘ်",
    "d": "တ်",
    "f": "ဖ်",
    "g": "ဂ်",
    "k": "က်",
    "l": "လ်",
    "m": "မ်",
    "n": "န်",
    "p": "ပ်",
    "r": "ရ်",
    "s": "စ့်",
    "t": "တ်",
    "v": "ဗ်",
    "z": "ဇ်",
}
_DIGRAPHS = {"ph": "ဖ", "ch": "ချ", "sh": "ရှ", "th": "သ", "wh": "ဝ", "qu": "ကွ", "ck": "က်"}
# Vowel sequences: (initial form, form after a consonant)
_VOWEL_SEQS = [
    ("eau", "အို", "ို"),
    ("ai", "အေ", "ေ"),
    ("ay", "အေ", "ေ"),
    ("ey", "အေ", "ေ"),
    ("ei", "အေ", "ေ"),
    ("ee", "အိ", "ိ"),
    ("ea", "အိ", "ိ"),
    ("ie", "အိ", "ိ"),
    ("eo", "အို", "ို"),
    ("oa", "အို", "ို"),
    ("ow", "အို", "ို"),
    ("oo", "အု", "ု"),
    ("ou", "အော", "ော"),
    ("au", "အော", "ော"),
    ("aw", "အော", "ော"),
    ("oi", "အိုင်", "ိုင်"),
    ("oy", "အိုင်", "ိုင်"),
    ("ew", "ယူ", "ယူ"),
    ("ue", "ယူ", "ယူ"),
    ("ui", "ယူ", "ယူ"),
    ("ia", "အိယာ", "ိယာ"),
    ("io", "အိအို", "ိအို"),
]
_VOWELS = {"a": ("အာ", "ာ"), "e": ("အီ", "ီ"), "i": ("အိ", "ိ"), "o": ("အို", "ို"), "u": ("အု", "ု")}


def transliterate_english(word: str) -> str:
    """Approximate Burmese-script spelling of an English word (loanword dictionary first,
    then phonetic grapheme rules). Approximation is deliberate: saying the word roughly
    beats dropping it, which loses the student's sentence meaning."""
    w = word.lower()
    if w in ENGLISH_LOANWORDS:
        return ENGLISH_LOANWORDS[w]
    if len(w) > 2 and w.endswith("e") and w[-2] not in "aeiou":
        w = w[:-1]  # silent final e
    out: list[str] = []
    i = 0
    after_consonant = False
    last_was_vowel = False
    while i < len(w):
        two = w[i : i + 2]
        if two == "ng":
            followed_by_vowel = i + 2 < len(w) and w[i + 2] in "aeiou"
            out.append("င်း" if last_was_vowel and followed_by_vowel else "င်")
            i += 2
            after_consonant = False
            last_was_vowel = False
            continue
        if two in _DIGRAPHS:
            out.append(_DIGRAPHS[two])
            i += 2
            after_consonant = True
            last_was_vowel = False
            continue
        seq = next((s for s in _VOWEL_SEQS if w.startswith(s[0], i)), None)
        if seq is not None:
            out.append(seq[2] if after_consonant else seq[1])
            i += len(seq[0])
            after_consonant = False
            last_was_vowel = True
            continue
        ch = w[i]
        if ch in _VOWELS:
            initial, medial = _VOWELS[ch]
            out.append(medial if after_consonant else initial)
            i += 1
            after_consonant = False
            last_was_vowel = True
            continue
        if ch == "x":
            out.append("ကစ်" if last_was_vowel else "အိတ်ခ်စ်")
            i += 1
            after_consonant = False
            last_was_vowel = False
            continue
        if ch == "y" and not (after_consonant or last_was_vowel):
            initial, medial = _VOWELS["i"]
            out.append(medial if after_consonant else initial)
            i += 1
            after_consonant = False
            last_was_vowel = True
            continue
        letter = _CONSONANTS.get(ch)
        if ch == "c":
            letter = "စ" if i + 1 < len(w) and w[i + 1] in "eiy" else "က"
        elif ch == "g":
            letter = "ဂျ" if i + 1 < len(w) and w[i + 1] in "eiy" else "ဂ"
        if letter is None:
            i += 1
            continue
        next_ch = w[i + 1] if i + 1 < len(w) else ""
        if last_was_vowel and ch in _CODAS and (not next_ch or next_ch not in "aeiou"):
            out.append(_CODAS[ch])
            after_consonant = False
            last_was_vowel = False
        else:
            out.append(letter)
            after_consonant = True
            last_was_vowel = False
        i += 1
    return "".join(out)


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
    # Known loanwords win even when short (Tab → တက်ဘ်, not spelled T-A-B).
    loanword = ENGLISH_LOANWORDS.get(token.lower())
    if loanword:
        return f" {loanword} "
    # Short tokens and acronyms are spelled out (x, pH, DNA, RNA). Longer English words
    # are transliterated into Burmese script so they are said (approximately) instead
    # of silently dropped.
    if len(token) <= 3 or (token.isupper() and len(token) <= 5):
        return " " + "".join(LETTER_NAMES[ch.lower()] for ch in token) + " "
    return f" {transliterate_english(token)} "


def prepare_for_speech(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _BRACKETED.sub(lambda m: m.group(0) if _has_myanmar(m.group(1)) else " ", text)
    text = _SPACED_MINUS.sub(" အနုတ် ", text)
    text = _SPACED_SLASH.sub(" အစား ", text)
    text = _DIGIT_SLASH.sub(r"\1 အစား \2", text)
    text = _STAR.sub(" အမြှောက် ", text)
    text = _NUMBER_TOKEN.sub(_number_replacement, text)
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
