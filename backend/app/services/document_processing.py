"""Educational documents -> clean, located text chunks (plan 6.2, 6.3).

Input formats:
- PDF with a text layer (pypdfium2). Pages without text can be OCR'd with Tesseract's
  Burmese model when it is installed (optional, see `ocr_available`).
- Plain text / Markdown (UTF-8), the easiest way to add curated notes:
      # Chapter title              -> chapter
      <!-- page 45 -->             -> printed page number for the text that follows

Every chunk keeps its chapter and printed page, so answers can cite them.

Burmese text must be Myanmar Unicode. Zawgyi-encoded documents (common in older Myanmar
PDFs) are detected and rejected with a clear message rather than stored as garbage.
"""

import hashlib
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from app.services.ocr import (
    IMAGE_SUFFIXES,
    OcrError,
    ocr_pil_image,
    tesseract_available,
)
from app.utils.myanmar import is_myanmar_char

# Chunks are sized for the e5 encoder (512 tokens) and for the tutor prompt.
MAX_CHUNK_CHARS = 700
MIN_CHUNK_CHARS = 120
OVERLAP_SENTENCES = 1
ZAWGYI_THRESHOLD = 0.95


class DocumentError(ValueError):
    """The document cannot be used (wrong encoding, no text, unsupported type)."""


@dataclass
class Page:
    number: int | None
    """Printed page number, if known."""
    text: str
    chapter: str | None = None
    ocr: bool = False


@dataclass
class Chunk:
    position: int
    content: str
    chapter: str | None
    page_number: int | None


@dataclass
class ProcessedDocument:
    sha256: str
    chunks: list[Chunk]
    pages_total: int
    pages_with_text: int
    pages_ocr: int = 0
    skipped_pages: list[int] = field(default_factory=list)
    """PDF page indexes (1-based) that had no text and could not be OCR'd."""


# --- Text cleanup ------------------------------------------------------------------------

_SPACES = re.compile(r"[ \t ​]+")
_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_MANY_NEWLINES = re.compile(r"\n{3,}")
# Characters PDF extraction often leaves behind.
_JUNK = str.maketrans({"­": None, "﻿": None, "\x00": None})


def normalize_text(text: str) -> str:
    """NFC, unify spaces and line breaks, join hyphenated line breaks."""
    text = unicodedata.normalize("NFC", text.translate(_JUNK)).replace("\r\n", "\n")
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    return _MANY_NEWLINES.sub("\n\n", "\n".join(lines)).strip()


_zawgyi_detector = None


def zawgyi_probability(text: str) -> float:
    """Probability (0..1) that Burmese text is Zawgyi-encoded (Google myanmar-tools)."""
    global _zawgyi_detector
    sample = "".join(ch for ch in text if is_myanmar_char(ch) or ch.isspace())[:5000]
    if len(sample.strip()) < 20:
        return 0.0
    if _zawgyi_detector is None:
        from myanmartools import ZawgyiDetector

        _zawgyi_detector = ZawgyiDetector()
    return float(_zawgyi_detector.get_zawgyi_probability(sample))


def check_unicode(text: str) -> None:
    if zawgyi_probability(text) >= ZAWGYI_THRESHOLD:
        raise DocumentError(
            "This document is Zawgyi-encoded. Convert it to Myanmar Unicode first "
            "(for example with the Rabbit converter or Google's converter) and add it again."
        )


# --- Chapter detection -------------------------------------------------------------------

# "အခန်း ၃", "အခန်း (၃)", "သင်ခန်းစာ ၂", "Chapter 3", "Unit 4", "Lesson 2" at a line start.
_CHAPTER_LINE = re.compile(
    r"^\s*(?:အခန်း|သင်ခန်းစာ|Chapter|CHAPTER|Unit|UNIT|Lesson|LESSON)\s*[\(\[]?"
    r"\s*[0-9၀-၉IVXivx]+\s*[\)\]]?.{0,80}$"
)


def detect_chapter(text: str) -> str | None:
    """The last chapter heading on a page, if any (headings are short lines)."""
    found = None
    for line in text.split("\n"):
        if _CHAPTER_LINE.match(line):
            found = line.strip()
    return found


# --- Readers -----------------------------------------------------------------------------

_PAGE_MARKER = re.compile(r"<!--\s*page\s+([0-9၀-၉]+)\s*-->", re.IGNORECASE)
_MD_HEADING = re.compile(r"^#{1,3}\s+(.+?)\s*$")
_MY_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")


def read_text_document(text: str) -> list[Page]:
    """Markdown/plain text: `# headings` set the chapter, `<!-- page N -->` the page."""
    pages: list[Page] = []
    chapter: str | None = None
    page_number: int | None = None
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            pages.append(Page(page_number, body, chapter))
        buffer.clear()

    for line in text.split("\n"):
        marker = _PAGE_MARKER.search(line)
        if marker:
            flush()
            page_number = int(marker.group(1).translate(_MY_DIGITS))
            continue
        heading = _MD_HEADING.match(line)
        if heading:
            flush()
            chapter = heading.group(1)
            continue
        buffer.append(line)
    flush()
    return pages


def ocr_available() -> bool:
    """True when Tesseract with Burmese ("mya") data is installed."""
    return tesseract_available()


def _ocr_page(page) -> str:  # pragma: no cover - needs Tesseract installed
    image = page.render(scale=300 / 72).to_pil()  # 300 dpi
    return ocr_pil_image(image)


def read_image_document(path: Path, *, page_offset: int = 0) -> list[Page]:
    """Single page photo (.png/.jpg/.webp) -> Page via Tesseract OCR."""
    from PIL import Image, UnidentifiedImageError

    if not ocr_available():
        raise DocumentError("OCR is not available right now. Install Tesseract OCR.")
    try:
        with Image.open(path) as raw_image:
            raw_image.load()
            image = raw_image.copy()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise DocumentError(f"Cannot open the image: {exc}") from exc
    try:
        text = ocr_pil_image(image)
    except OcrError as exc:
        raise DocumentError(exc.message) from exc
    return [Page(1 + page_offset, normalize_text(text), ocr=True)]


def read_pdf(path: Path, *, page_offset: int = 0, ocr: bool | None = None) -> list[Page]:
    """PDF -> pages. Printed page number = PDF page index (1-based) + page_offset."""
    import pypdfium2 as pdfium

    use_ocr = ocr_available() if ocr is None else ocr
    pages: list[Page] = []
    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        raise DocumentError(f"Cannot open the PDF: {exc}") from exc
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            text = page.get_textpage().get_text_range()
            used_ocr = False
            if len(text.strip()) < 20 and use_ocr:
                text = _ocr_page(page)
                used_ocr = True
            pages.append(Page(index + 1 + page_offset, normalize_text(text), ocr=used_ocr))
    finally:
        pdf.close()
    return pages


# --- Chunking ------------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"(?<=[။?!])\s+|(?<=\.)\s+(?=[A-Zက-႟])|\n{2,}")


def _sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_END.split(text) if p and p.strip()]
    out: list[str] = []
    for part in parts:
        # A single very long "sentence" (no punctuation) is cut at line breaks, then spaces.
        while len(part) > MAX_CHUNK_CHARS:
            cut = part.rfind("\n", 0, MAX_CHUNK_CHARS)
            if cut < MIN_CHUNK_CHARS:
                cut = part.rfind(" ", 0, MAX_CHUNK_CHARS)
            if cut < MIN_CHUNK_CHARS:
                cut = MAX_CHUNK_CHARS
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    """Group whole sentences into chunks of at most MAX_CHUNK_CHARS, never across pages
    (so each chunk has one page number) and never across chapters. The last sentence of a
    chunk is repeated at the start of the next, so an explanation split between two
    chunks keeps its context."""
    chunks: list[Chunk] = []
    chapter: str | None = None
    for page in pages:
        chapter = page.chapter or detect_chapter(page.text) or chapter
        sentences = _sentences(page.text)
        current: list[str] = []
        for sentence in sentences:
            if current and len(" ".join([*current, sentence])) > MAX_CHUNK_CHARS:
                chunks.append(Chunk(len(chunks), " ".join(current), chapter, page.number))
                current = current[-OVERLAP_SENTENCES:] if OVERLAP_SENTENCES else []
                if len(" ".join([*current, sentence])) > MAX_CHUNK_CHARS:
                    current = []
            current.append(sentence)
        if current:
            text = " ".join(current)
            # Merge a tiny tail into the previous chunk of the same page.
            if (
                len(text) < MIN_CHUNK_CHARS
                and chunks
                and chunks[-1].page_number == page.number
                and len(chunks[-1].content) + len(text) + 1 <= MAX_CHUNK_CHARS * 1.3
            ):
                chunks[-1].content += " " + text
            else:
                chunks.append(Chunk(len(chunks), text, chapter, page.number))
    return [c for c in chunks if any(ch.isalnum() for ch in c.content)]


# --- Entry point ---------------------------------------------------------------------------

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", *IMAGE_SUFFIXES}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def process_document(
    path: Path, *, page_offset: int = 0, ocr: bool | None = None
) -> ProcessedDocument:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise DocumentError(f"Unsupported file type {suffix!r}: use PDF, .txt, .md or an image.")
    if suffix == ".pdf":
        pages = read_pdf(path, page_offset=page_offset, ocr=ocr)
    elif suffix in IMAGE_SUFFIXES:
        if ocr is False:
            raise DocumentError("OCR is required to read image files.")
        pages = read_image_document(path, page_offset=page_offset)
    else:
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentError("Text files must be UTF-8 encoded.") from exc
        pages = read_text_document(normalize_text(raw))

    with_text = [p for p in pages if p.text.strip()]
    if not with_text:
        hint = "" if suffix != ".pdf" else " It may be a scanned PDF: install Tesseract OCR."
        raise DocumentError("No text could be read from this document." + hint)
    check_unicode("\n".join(p.text for p in with_text[:20]))

    skipped = [i + 1 for i, p in enumerate(pages) if not p.text.strip()]
    return ProcessedDocument(
        sha256=file_sha256(path),
        chunks=chunk_pages(with_text),
        pages_total=len(pages),
        pages_with_text=len(with_text),
        pages_ocr=sum(p.ocr for p in pages),
        skipped_pages=skipped if suffix == ".pdf" else [],
    )


def iter_chunk_text(chunks: list[Chunk]) -> Iterator[str]:
    yield from (c.content for c in chunks)
