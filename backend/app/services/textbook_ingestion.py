"""Add, list and remove textbooks: document -> chunks -> embeddings -> database (plan 6.1-6.4).

Only legally obtained, authorized materials may be added (plan 6.1). The source file is not
copied into the database; only its extracted text chunks and their locations are.
"""

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.seed import ensure_curriculum, get_subject
from app.models import Grade, Subject, Textbook, TextbookChunk
from app.services.document_processing import DocumentError, ProcessedDocument, process_document
from app.services.rag.embedder import TextEmbedder
from app.utils.myanmar import is_myanmar_char

logger = logging.getLogger(__name__)


def detect_language(text: str) -> str:
    """ "my" if the text is mostly Myanmar script, otherwise "en".

    Burmese books often contain English terms in brackets, so Burmese wins whenever at least
    a third of the letters are Myanmar script.
    """
    myanmar = sum(1 for ch in text if is_myanmar_char(ch))
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if myanmar == 0 and latin == 0:
        return "my"
    return "my" if myanmar >= (myanmar + latin) / 3 else "en"


@dataclass(frozen=True)
class IngestResult:
    textbook_id: uuid.UUID
    chunks: int
    document: ProcessedDocument
    language: str = "my"


@dataclass(frozen=True)
class TextbookInfo:
    id: uuid.UUID
    grade: int
    subject: str
    title: str
    author: str | None
    edition: str | None
    chunks: int
    pages: int
    embedded: bool
    language: str = "my"


def ingest_textbook(
    session: Session,
    path: Path,
    *,
    grade: int,
    subject: str,
    title: str,
    embedder: TextEmbedder | None,
    author: str | None = None,
    edition: str | None = None,
    page_offset: int = 0,
    ocr: bool | None = None,
    language: str | None = None,
    file_name: str | None = None,
) -> IngestResult:
    """`language`: "my" or "en"; None detects it from the text."""
    ensure_curriculum(session)
    subject_row = get_subject(session, grade, subject)
    if subject_row is None:
        raise DocumentError(f"Unknown grade/subject: {grade}/{subject}.")
    if not title.strip():
        raise DocumentError("A title is required (it is read out when citing the textbook).")

    document = process_document(path, page_offset=page_offset, ocr=ocr)
    if session.scalar(select(Textbook).where(Textbook.source_sha256 == document.sha256)):
        raise DocumentError("This file has already been added.")
    if not document.chunks:
        raise DocumentError("The document produced no usable text chunks.")
    if language is None:
        language = detect_language(" ".join(c.content for c in document.chunks[:40]))
    if language not in ("my", "en"):
        raise DocumentError(f"Unsupported language {language!r}: use my or en.")

    embeddings: np.ndarray | None = None
    if embedder is not None:
        embeddings = embedder.embed_passages([c.content for c in document.chunks])

    textbook = Textbook(
        grade_id=subject_row.grade_id,
        subject_id=subject_row.id,
        title=title.strip(),
        author=author,
        edition=edition,
        file_path=file_name or path.name,
        language=language,
        source_sha256=document.sha256,
        embedding_model=embedder.name if embedder else None,
    )
    session.add(textbook)
    session.flush()
    for i, chunk in enumerate(document.chunks):
        session.add(
            TextbookChunk(
                textbook_id=textbook.id,
                position=chunk.position,
                chapter=chunk.chapter,
                page_number=chunk.page_number,
                content=chunk.content,
                embedding=None if embeddings is None else embeddings[i].tobytes(),
            )
        )
    session.flush()
    logger.info("added textbook %s: %d chunks", textbook.id, len(document.chunks))
    return IngestResult(textbook.id, len(document.chunks), document, language)


def list_textbooks(session: Session) -> list[TextbookInfo]:
    rows = session.execute(
        select(
            Textbook,
            Grade.level,
            Subject.code,
            func.count(TextbookChunk.id),
            func.count(func.distinct(TextbookChunk.page_number)),
            func.count(TextbookChunk.embedding),
        )
        .join(Grade, Textbook.grade_id == Grade.id)
        .join(Subject, Textbook.subject_id == Subject.id)
        .outerjoin(TextbookChunk, TextbookChunk.textbook_id == Textbook.id)
        .group_by(Textbook.id, Grade.level, Subject.code)
        .order_by(Grade.level, Subject.code, Textbook.title)
    ).all()
    return [
        TextbookInfo(
            t.id,
            level,
            code,
            t.title,
            t.author,
            t.edition,
            n,
            pages,
            n > 0 and embedded == n,
            t.language or "my",
        )
        for t, level, code, n, pages, embedded in rows
    ]


def delete_textbook(session: Session, textbook_id: uuid.UUID) -> bool:
    textbook = session.get(Textbook, textbook_id)
    if textbook is None:
        return False
    session.delete(textbook)
    session.flush()
    return True


def reembed_all(session: Session, embedder: TextEmbedder) -> int:
    """Recompute every chunk's embedding (after changing the embedding model)."""
    chunks = list(session.scalars(select(TextbookChunk).order_by(TextbookChunk.id)))
    vectors = embedder.embed_passages([c.content for c in chunks])
    for chunk, vector in zip(chunks, vectors, strict=True):
        chunk.embedding = vector.tobytes()
    for textbook in session.scalars(select(Textbook)):
        textbook.embedding_model = embedder.name
    session.flush()
    return len(chunks)
