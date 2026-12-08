"""Braille translation and printable/embossable BRF file export endpoints."""

import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.api.errors import api_error, error_responses
from app.core.curriculum import Language
from app.db.database import get_sessionmaker, session_scope
from app.models import Textbook, TextbookChunk, TextbookPart
from app.schemas.braille import (
    BookBrailleResponse,
    BookBrailleSource,
    BrailleFormat,
    BrailleTranslateRequest,
    BrailleTranslateResponse,
)
from app.services.braille import LINE_CELLS, PAGE_LINES, BrailleService, to_brf, wrap_braille

router = APIRouter(prefix="/api/braille", tags=["braille"])


def get_braille_service(request: Request) -> BrailleService:
    braille = getattr(request.app.state, "braille", None)
    if braille is None:
        raise api_error(
            503, "braille_unavailable", "Braille translation is not available right now."
        )
    return braille


Braille = Annotated[BrailleService, Depends(get_braille_service)]


def _format_braille(
    service: BrailleService,
    text: str,
    language: Language,
    *,
    contracted: bool,
    width: int = LINE_CELLS,
) -> tuple[str, str, int]:
    """Return (wrapped_unicode, brf, page_count)."""
    raw_unicode = service.translate(text, language, contracted=contracted)
    lines = wrap_braille(raw_unicode, width=width)
    wrapped_unicode = "\n".join(lines)
    brf = to_brf(raw_unicode, width=width, page_lines=PAGE_LINES)
    pages = max(1, brf.count("\f") + 1)
    return wrapped_unicode, brf, pages


def _safe_filename(title: str, suffix: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", title).strip("-")[:48] or "myetsi-book"
    return f"{slug}.{suffix}"


def _attachment(content: str, filename: str, *, media_type: str) -> Response:
    return Response(
        content=content.encode("utf-8"),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _load_book_text(
    book_id: uuid.UUID,
    *,
    chapter: str | None,
    source: BookBrailleSource,
    sessions=None,
) -> tuple[str, Language, str]:
    """Read textbook title, language and text (from chunks or summaries) in one DB session."""
    if sessions is None:
        sessions = get_sessionmaker()
    with session_scope(sessions) as session:
        book = session.get(Textbook, book_id)
        if book is None:
            raise api_error(404, "book_not_found", "No book with this id.")
        language: Language = "en" if book.language == "en" else "my"

        blocks: list[str] = [book.title]
        if source == "summary":
            stmt = (
                select(TextbookPart)
                .where(TextbookPart.textbook_id == book_id, TextbookPart.status == "ready")
                .order_by(TextbookPart.position)
            )
            if chapter is not None:
                stmt = stmt.where(TextbookPart.chapter == chapter)
            parts = session.scalars(stmt).all()
            if not parts:
                raise api_error(404, "no_text", "No ready summary text found for this book.")
            last_ch: str | None = None
            for part in parts:
                if part.chapter and part.chapter != last_ch:
                    blocks.append(part.chapter)
                    last_ch = part.chapter
                if part.summary:
                    blocks.append(part.summary)
        else:
            stmt_c = (
                select(TextbookChunk)
                .where(TextbookChunk.textbook_id == book_id)
                .order_by(TextbookChunk.position)
            )
            if chapter is not None:
                stmt_c = stmt_c.where(TextbookChunk.chapter == chapter)
            chunks = session.scalars(stmt_c).all()
            if not chunks:
                raise api_error(404, "no_text", "No text found for this book or chapter.")
            last_ch = None
            last_page: int | None = None
            for chunk in chunks:
                if chunk.chapter and chunk.chapter != last_ch:
                    blocks.append(chunk.chapter)
                    last_ch = chunk.chapter
                if chunk.page_number is not None and chunk.page_number != last_page:
                    page_label = (
                        f"Page {chunk.page_number}"
                        if language == "en"
                        else f"စာမျက်နှာ {chunk.page_number}"
                    )
                    blocks.append(page_label)
                    last_page = chunk.page_number
                blocks.append(chunk.content)

        return book.title, language, "\n\n".join(blocks)


@router.post(
    "/translate",
    response_model=BrailleTranslateResponse,
    responses=error_responses(422, 503),
)
async def translate_text(
    body: BrailleTranslateRequest, braille: Braille
) -> BrailleTranslateResponse:
    """Convert Burmese or English text to Unicode Braille and embosser-ready BRF."""
    text = body.text.strip()
    if not text:
        raise api_error(422, "empty_text", "No text to translate.")
    unicode_out, brf_out, pages = await run_in_threadpool(
        _format_braille,
        braille,
        text,
        body.language,
        contracted=body.contracted,
        width=body.width,
    )
    return BrailleTranslateResponse(
        unicode=unicode_out,
        brf=brf_out,
        language=body.language,
        contracted=body.contracted,
        pages=pages,
    )


@router.get(
    "/books/{book_id}",
    response_model=BookBrailleResponse,
    responses=error_responses(404, 503),
)
async def book_braille(
    book_id: uuid.UUID,
    request: Request,
    braille: Braille,
    chapter: str | None = None,
    source: BookBrailleSource = "text",
    contracted: bool = False,
    format: BrailleFormat = "brf",
    download: bool = False,
    width: Annotated[int, Query(ge=20, le=60)] = LINE_CELLS,
) -> BookBrailleResponse | Response:
    """Export a textbook (or chapter / summary) as Unicode Braille or printable .brf."""
    study = getattr(request.app.state, "study", None)
    sessions = getattr(study, "sessions", None)
    title, language, text = await run_in_threadpool(
        _load_book_text, book_id, chapter=chapter, source=source, sessions=sessions
    )
    if len(text) > 100_000:
        raise api_error(
            422,
            "braille_text_too_long",
            "This textbook section is too large to export at once. Please select a single chapter.",
        )
    unicode_out, brf_out, pages = await run_in_threadpool(
        _format_braille, braille, text, language, contracted=contracted, width=width
    )
    if download:
        if format == "unicode":
            return _attachment(
                unicode_out,
                _safe_filename(title, "braille.txt"),
                media_type="text/plain; charset=utf-8",
            )
        return _attachment(
            brf_out,
            _safe_filename(title, "brf"),
            media_type="text/plain; charset=ascii",
        )
    return BookBrailleResponse(
        book_id=book_id,
        title=title,
        language=language,
        source=source,
        contracted=contracted,
        unicode=unicode_out,
        brf=brf_out,
        pages=pages,
    )
