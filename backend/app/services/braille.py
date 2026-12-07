"""Braille translation for printable / embossable Braille files (proposal feature 6).

Burmese: uses the official liblouis Burmese tables (my-g1.utb uncontracted, my-g2.ctb
contracted; made with the Myanmar Association of the Blind, LGPL-2.1). Only the table DATA is
read here; this module interprets the subset of liblouis rules those tables use:
  - one-character rules (letter, sign, punctuation, digit, ...),
  - multi-character `always` rules (longest match wins), `endword` rules,
  - the two Burmese reordering rules (`correct`): the vowel sign ေ is written before its
    consonant (and medials), and ု + ံ becomes ံ + ု,
  - the number sign before digits, and the capital signs for Latin letters.
It is checked against liblouis's own Burmese test cases (tests/test_braille.py).

English: Unified English Braille grade 1 (uncontracted), implemented directly: letters,
capitals (letter, word), numbers (number sign, grade 1 indicator after a number) and common
punctuation.

Output: Unicode Braille (for screens and refreshable displays) and BRF, the North American
ASCII Braille file that embossers print.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

#: dot pattern (bit 0 = dot 1 ... bit 5 = dot 6) -> North American Braille ASCII (BRF).
BRF_TABLE = " A1B'K2L@CIF/MSP\"E3H9O6R^DJG>NTQ,*5<-U8V.%[$+X!&;:4\\0Z7(_?W]#Y)="

LINE_CELLS = 40  # standard embosser line length
PAGE_LINES = 25

_ESCAPE = re.compile(r"\\x([0-9a-fA-F]{4})|\\s|\\t")


def _unescape(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        if m.group(0) == "\\s":
            return " "
        if m.group(0) == "\\t":
            return "\t"
        return chr(int(m.group(1), 16))

    return _ESCAPE.sub(repl, text)


def dots_to_cells(dots: str) -> list[int]:
    """'1-356' -> [0b000001, 0b110100]; '0' is a blank cell."""
    cells = []
    for part in dots.split("-"):
        value = 0
        for d in part:
            if d in "123456":
                value |= 1 << (int(d) - 1)
        cells.append(value)
    return cells


def cells_to_unicode(cells: list[int]) -> str:
    return "".join(chr(0x2800 + c) for c in cells)


def unicode_to_brf(braille: str) -> str:
    out = []
    for ch in braille:
        code = ord(ch)
        if 0x2800 <= code <= 0x283F:
            out.append(BRF_TABLE[code - 0x2800])
        elif ch in "\n ":
            out.append(ch)
    return "".join(out)


# --- liblouis table reader (Burmese) ---------------------------------------------------------

_CHAR_OPCODES = {
    "letter",
    "lowercase",
    "uppercase",
    "sign",
    "punctuation",
    "math",
    "digit",
    "litdigit",
}


@dataclass
class LouisTable:
    chars: dict[str, list[int]] = field(default_factory=dict)
    always: dict[str, list[int]] = field(default_factory=dict)
    endword: dict[str, list[int]] = field(default_factory=dict)
    digits: dict[str, list[int]] = field(default_factory=dict)
    numsign: list[int] = field(default_factory=list)
    capsletter: list[int] = field(default_factory=list)
    begcapsword: list[int] = field(default_factory=list)
    lowercase_of: dict[str, str] = field(default_factory=dict)
    consonants: set[str] = field(default_factory=set)
    medials: set[str] = field(default_factory=set)
    max_len: int = 1

    def load(self, path: Path) -> None:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if parts[0] == "noback":
                parts = parts[1:]
            if not parts:
                continue
            op, args = parts[0], parts[1:]
            if op == "include":
                self.load(path.parent / args[0]) if args[0].startswith("my-") else None
            elif op in _CHAR_OPCODES and len(args) >= 2:
                chars, dots = _unescape(args[0]), dots_to_cells(args[1])
                if op in ("digit", "litdigit"):
                    self.digits[chars] = dots
                else:
                    self.chars.setdefault(chars, dots)
            elif op == "base" and len(args) >= 3 and args[0] == "uppercase":
                self.lowercase_of[_unescape(args[1])] = _unescape(args[2])
            elif op == "always" and len(args) >= 2:
                chars = _unescape(args[0])
                self.always.setdefault(chars, dots_to_cells(args[1]))
                self.max_len = max(self.max_len, len(chars))
            elif op == "endword" and len(args) >= 2:
                chars = _unescape(args[0])
                self.endword.setdefault(chars, dots_to_cells(args[1]))
                self.max_len = max(self.max_len, len(chars))
            elif op == "numsign":
                self.numsign = dots_to_cells(args[0])
            elif op == "capsletter":
                self.capsletter = dots_to_cells(args[0])
            elif op == "begcapsword":
                self.begcapsword = dots_to_cells(args[0])
            elif op == "attribute" and len(args) >= 2:
                values = set(_unescape(args[1]))
                if args[0] == "consonants":
                    self.consonants |= values
                elif args[0] == "accentletters":
                    self.medials |= values


def _reorder_burmese(text: str, table: LouisTable) -> str:
    """The table's `correct` rules: consonant (+ up to 2 medials) + ေ -> ေ + consonant (+
    medials); ု + ံ -> ံ + ု."""
    text = text.replace("ုံ", "ံု")
    out = list(text)
    i = 0
    while i < len(out):
        if out[i] == "ေ" and i > 0:
            j = i - 1
            while j >= 0 and out[j] in table.medials and i - j <= 2:
                j -= 1
            if j >= 0 and out[j] in table.consonants:
                out.insert(j, out.pop(i))
        i += 1
    return "".join(out)


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or unicodedata.category(ch).startswith("M")


class BurmeseBraille:
    def __init__(self, tables_dir: Path, *, contracted: bool = False):
        self.table = LouisTable()
        self.table.load(tables_dir / ("my-g2.ctb" if contracted else "my-g1.utb"))

    def translate(self, text: str) -> str:
        t = self.table
        text = _reorder_burmese(unicodedata.normalize("NFC", text), t)
        out: list[int] = []
        i = 0
        in_number = False
        while i < len(text):
            ch = text[i]
            if ch in " \t\n":
                out.append(-1 if ch == "\n" else 0)
                in_number = False
                i += 1
                continue
            if ch in t.digits:
                if not in_number:
                    out += t.numsign
                    in_number = True
                out += t.digits[ch]
                i += 1
                continue
            if in_number and ch in ".," and i + 1 < len(text) and text[i + 1] in t.digits:
                out += dots_to_cells("46" if ch == "." else "2")
                i += 1
                continue
            in_number = False
            # Latin capitals: whole word in capitals -> word sign, else letter sign.
            if ch in t.lowercase_of:
                word = re.match(r"[A-Za-z]+", text[i:])
                letters = word.group(0) if word else ch
                if len(letters) > 1 and letters.isupper():
                    out += t.begcapsword
                    for c in letters:
                        out += t.chars.get(t.lowercase_of.get(c, c), [])
                    i += len(letters)
                    continue
                out += t.capsletter + t.chars.get(t.lowercase_of[ch], [])
                i += 1
                continue
            # Longest multi-character rule first.
            matched = False
            for length in range(min(t.max_len, len(text) - i), 1, -1):
                piece = text[i : i + length]
                end = i + length >= len(text) or not _is_word_char(text[i + length])
                if piece in t.endword and end:
                    out += t.endword[piece]
                elif piece in t.always:
                    out += t.always[piece]
                else:
                    continue
                i += length
                matched = True
                break
            if matched:
                continue
            if ch in t.always:
                out += t.always[ch]
            elif ch in t.chars:
                out += t.chars[ch]
            i += 1
        # Blank cells between words are written as ordinary spaces (easier to wrap and read).
        return "".join("\n" if c == -1 else " " if c == 0 else chr(0x2800 + c) for c in out)


# --- English: Unified English Braille, grade 1 -------------------------------------------------

_UEB_LETTERS = {
    c: d
    for c, d in zip(
        "abcdefghijklmnopqrstuvwxyz",
        "1 12 14 145 15 124 1245 125 24 245 13 123 134 1345 135 1234 12345 1235 234 2345 "
        "136 1236 2456 1346 13456 1356".split(),
        strict=True,
    )
}
_UEB_DIGITS = dict(zip("1234567890", "1 12 14 145 15 124 1245 125 24 245".split(), strict=True))
_UEB_PUNCT = {
    ",": "2",
    ";": "23",
    ":": "25",
    ".": "256",
    "!": "235",
    "?": "236",
    "'": "3",
    "-": "36",
    "(": "5-126",
    ")": "5-345",
    "/": "456-34",
    "&": "4-12346",
    "%": "46-356",
    "+": "5-235",
    "=": "5-2356",
    "*": "5-35",
    "@": "4-1",
    "#": "456-1456",
    "’": "3",
    "‘": "6-236",
    "“": "236",
    "”": "356",
    "–": "6-36",
    "—": "6-36",
}


def english_ueb_g1(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    out: list[str] = []
    i = 0
    in_number = False
    while i < len(text):
        ch = text[i]
        if ch in " \t\n":
            out.append(ch if ch == "\n" else " ")
            in_number = False
            i += 1
            continue
        if ch in _UEB_DIGITS:
            if not in_number:
                out.append("3456")
                in_number = True
            out.append(_UEB_DIGITS[ch])
            i += 1
            continue
        if in_number and ch in ".," and i + 1 < len(text) and text[i + 1] in _UEB_DIGITS:
            out.append("256" if ch == "." else "2")
            i += 1
            continue
        lower = ch.lower()
        if lower in _UEB_LETTERS:
            if in_number and lower in "abcdefghij":
                out.append("56")  # grade 1 indicator: a letter a-j right after a number
            in_number = False
            word = re.match(r"[A-Za-z]+", text[i:])
            letters = word.group(0) if word else ch
            if len(letters) > 1 and letters.isupper():
                out.append("6-6")
                out += [_UEB_LETTERS[c.lower()] for c in letters]
                i += len(letters)
                continue
            if ch.isupper():
                out.append("6")
            out.append(_UEB_LETTERS[lower])
            i += 1
            continue
        in_number = False
        if ch == '"':
            opening = i == 0 or text[i - 1] in " \t\n(["
            out.append("236" if opening else "356")
        elif ch in _UEB_PUNCT:
            out.append(_UEB_PUNCT[ch])
        i += 1
    cells: list[str] = []
    for piece in out:
        if piece in (" ", "\n"):
            cells.append(piece)
        else:
            cells.append(cells_to_unicode(dots_to_cells(piece)))
    return "".join(cells)


# --- Formatting for printing --------------------------------------------------------------------


def wrap_braille(braille: str, width: int = LINE_CELLS) -> list[str]:
    """Wrap at blank cells to embosser lines of `width` cells (long words are split)."""
    lines: list[str] = []
    for paragraph in braille.split("\n"):
        current = ""
        for word in paragraph.split(" "):
            while len(word) > width:
                if current:
                    lines.append(current)
                    current = ""
                lines.append(word[:width])
                word = word[width:]
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= width:
                current += " " + word
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def to_brf(braille: str, width: int = LINE_CELLS, page_lines: int = PAGE_LINES) -> str:
    """A BRF file: ASCII Braille, `width` cells per line, form feed between pages."""
    lines = [unicode_to_brf(line) for line in wrap_braille(braille, width)]
    pages = [lines[i : i + page_lines] for i in range(0, len(lines), page_lines)] or [[]]
    return "\f".join("\r\n".join(page) + "\r\n" for page in pages)


# --- Service -------------------------------------------------------------------------------

TABLES_DIR = Path(__file__).resolve().parent.parent / "data" / "braille"


class BrailleService:
    """Text -> Braille in the text's language (Burmese tables or English UEB grade 1)."""

    def __init__(self, tables_dir: Path = TABLES_DIR):
        self.uncontracted = BurmeseBraille(tables_dir, contracted=False)
        self.contracted = BurmeseBraille(tables_dir, contracted=True)

    def translate(self, text: str, language: str, *, contracted: bool = False) -> str:
        if language == "en":
            return english_ueb_g1(text)
        engine = self.contracted if contracted else self.uncontracted
        return engine.translate(text)
