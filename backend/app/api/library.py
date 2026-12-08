"""Library: textbooks for summaries and quizzes.

Helpers (accounts with the "admin" role) upload and delete books. Everyone, guests too, can
list books, hear summaries and take quizzes. Reading never calls the AI: summaries and quiz
questions are made once, in the background, after a book is uploaded
(app/services/study_material.py).

Upload: POST the file itself as the request body (like audio uploads), with the title and
subject in the query and the original file name in the X-File-Name header (URL-encoded).
"""

import logging
import tempfile
import uuid
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.auth import TrustedOrigin, current_account, optional_account
from app.api.errors import api_error, error_responses
from app.core.config import Settings, get_settings
from app.core.curriculum import SUPPORTED_GRADES, SubjectId
from app.db.database import session_scope
from app.schemas.library import (
    AnswerRequest,
    AnswerResponse,
    Book,
    BooksResponse,
    Chapter,
    QuizQuestionOut,
    QuizResponse,
    SummaryPartOut,
    SummaryResponse,
)
from app.services.accounts import AccountInfo
from app.services.document_processing import SUPPORTED_SUFFIXES, DocumentError
from app.services.quiz_answers import understand_answer
from app.services.study_material import BookInfo, StudyMaterialService
from app.services.textbook_ingestion import delete_textbook, ingest_textbook
from app.utils.english_speech import english_segments
from app.utils.speech_text import speech_segments

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/library", tags=["library"])

MAX_QUIZ_QUESTIONS = 20


def get_study(request: Request) -> StudyMaterialService:
    study = getattr(request.app.state, "study", None)
    if study is None:
        raise api_error(503, "library_unavailable", "The library is not available right now.")
    return study


Study = Annotated[StudyMaterialService, Depends(get_study)]


def is_helper(account: AccountInfo | None) -> bool:
    return account is not None and account.role == "admin"


def require_helper(account: Annotated[AccountInfo, Depends(current_account)]) -> AccountInfo:
    if not is_helper(account):
        raise api_error(403, "forbidden", "Only helpers can manage books.")
    return account


Helper = Depends(require_helper)


def to_book(info: BookInfo) -> Book:
    chapters = []
    for name in info.chapters:
        parts = [p for p in info.parts if p.chapter == name]
        chapters.append(
            Chapter(
                name=name,
                parts=len(parts),
                parts_ready=sum(p.status == "ready" for p in parts),
                questions=sum(p.questions for p in parts),
            )
        )
    return Book(
        id=info.id,
        title=info.title,
        grade=info.grade,
        subject=info.subject,
        language="en" if info.language == "en" else "my",
        status=info.status,  # type: ignore[arg-type]
        parts_total=len(info.parts),
        parts_ready=info.parts_ready,
        chapters=chapters,
    )


def _reload_retrieval(request: Request) -> None:
    retrieval = getattr(request.app.state, "retrieval", None)
    if retrieval is not None:
        retrieval.reload()


# --- Everyone -----------------------------------------------------------------------------


@router.get("/books", response_model=BooksResponse)
async def list_books(
    study: Study,
    account: Annotated[AccountInfo | None, Depends(optional_account)],
    grade: int | None = None,
    subject: SubjectId | None = None,
) -> BooksResponse:
    books = await run_in_threadpool(study.list_books, grade, subject)
    return BooksResponse(books=[to_book(b) for b in books], can_manage=is_helper(account))


@router.get(
    "/books/{book_id}/summary", response_model=SummaryResponse, responses=error_responses(404)
)
async def book_summary(
    book_id: uuid.UUID, study: Study, chapter: str | None = None
) -> SummaryResponse:
    """Ready summaries of one chapter (`chapter` = its name) or of the whole book."""
    books = {b.id: b for b in await run_in_threadpool(study.list_books)}
    book = books.get(book_id)
    if book is None:
        raise api_error(404, "book_not_found", "No book with this id.")
    parts = await run_in_threadpool(study.summary, book_id, chapter)
    split = english_segments if book.language == "en" else speech_segments
    return SummaryResponse(
        book_id=book.id,
        title=book.title,
        language="en" if book.language == "en" else "my",
        parts=[
            SummaryPartOut(
                id=p.id,
                chapter=p.chapter,
                first_page=p.first_page,
                last_page=p.last_page,
                summary=p.summary,
                segments=split(p.summary),
            )
            for p in parts
        ],
    )


@router.get("/books/{book_id}/quiz", response_model=QuizResponse, responses=error_responses(404))
async def book_quiz(
    book_id: uuid.UUID,
    study: Study,
    chapter: str | None = None,
    count: Annotated[int, Query(ge=1, le=MAX_QUIZ_QUESTIONS)] = 5,
) -> QuizResponse:
    """Questions (without answers) from one chapter or the whole book, in random order."""
    books = {b.id: b for b in await run_in_threadpool(study.list_books)}
    book = books.get(book_id)
    if book is None:
        raise api_error(404, "book_not_found", "No book with this id.")
    items = await run_in_threadpool(study.quiz, book_id, chapter, count)
    return QuizResponse(
        book_id=book.id,
        title=book.title,
        language="en" if book.language == "en" else "my",
        questions=[
            QuizQuestionOut(id=q.id, question=q.question, options=q.options, page=q.page)
            for q in items
        ],
    )


@router.post(
    "/quiz/{question_id}/answer",
    response_model=AnswerResponse,
    responses=error_responses(404, 422),
)
async def answer_question(question_id: uuid.UUID, body: AnswerRequest, study: Study):
    """Check an answer: a chosen index, or spoken/typed text the server interprets.
    Answers are not stored (and the spoken text is never logged)."""
    index = body.index
    if index is None:
        found = await run_in_threadpool(study.options_of, question_id)
        if found is None:
            raise api_error(404, "question_not_found", "No question with this id.")
        options, language = found
        index = understand_answer(body.text or "", options, language)
        if index is None:
            return AnswerResponse(understood=False)
    result = await run_in_threadpool(study.check, question_id, index)
    if result is None:
        raise api_error(404, "question_not_found", "No question with this id.")
    return AnswerResponse(
        understood=True,
        chosen_index=index,
        correct=result.correct,
        correct_index=result.correct_index,
        correct_option=result.correct_option,
        explanation=result.explanation,
        page=result.page,
        last_page=result.last_page,
    )


# --- Helpers ------------------------------------------------------------------------------

_DOCUMENT_ERROR_CODES = (
    ("already been added", "already_added"),
    ("Zawgyi", "zawgyi"),
    ("UTF-8", "bad_encoding"),
    ("No text could be read", "no_text"),
    ("no usable text", "no_text"),
    ("Cannot open the PDF", "bad_pdf"),
    ("Cannot open the image", "bad_image"),
    ("OCR is not available", "ocr_unavailable"),
    ("title is required", "title_required"),
)


def _document_error_code(exc: DocumentError) -> str:
    message = str(exc)
    return next((code for text, code in _DOCUMENT_ERROR_CODES if text in message), "bad_document")


async def _read_upload(request: Request, max_bytes: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise api_error(413, "too_large", f"The file is larger than {max_bytes} bytes.")
    buffer = bytearray()
    async for chunk in request.stream():
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise api_error(413, "too_large", f"The file is larger than {max_bytes} bytes.")
    return bytes(buffer)


@router.post(
    "/books",
    status_code=201,
    response_model=Book,
    dependencies=[TrustedOrigin, Helper],
    responses=error_responses(400, 401, 403, 409, 413, 415, 422),
)
async def upload_book(
    request: Request,
    study: Study,
    settings: Annotated[Settings, Depends(get_settings)],
    title: Annotated[str, Query(min_length=1, max_length=300)],
    subject: SubjectId,
    grade: int = 12,
) -> Book:
    """Add a book (PDF, .txt or .md; Burmese or English, detected from the text), then make
    its summaries and quiz questions in the background."""
    if grade not in SUPPORTED_GRADES:
        raise api_error(422, "unsupported_grade", f"Grade {grade} is not supported yet.")
    file_name = unquote(request.headers.get("x-file-name", "")).strip() or "book.txt"
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise api_error(415, "unsupported_type", "Use a PDF, .txt, .md or image file.")
    data = await _read_upload(request, settings.library_max_upload_bytes)
    if not data:
        raise api_error(400, "empty", "The file is empty.")

    retrieval = getattr(request.app.state, "retrieval", None)
    embedder = getattr(retrieval, "embedder", None)

    def ingest() -> uuid.UUID:
        # Ingestion reads a file path; the copy is deleted right after.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / f"upload{suffix}"
            path.write_bytes(data)
            with session_scope(study.sessions) as session:
                result = ingest_textbook(
                    session,
                    path,
                    grade=grade,
                    subject=subject,
                    title=title,
                    embedder=embedder,
                    file_name=Path(file_name).name[:200],
                )
                return result.textbook_id

    try:
        book_id = await run_in_threadpool(ingest)
    except DocumentError as exc:
        code = _document_error_code(exc)
        raise api_error(409 if code == "already_added" else 422, code, str(exc)) from exc
    await run_in_threadpool(_reload_retrieval, request)
    if study.available:
        await study.request(book_id)
    books = {b.id: b for b in await run_in_threadpool(study.list_books)}
    logger.info("helper added book %s", book_id)
    return to_book(books[book_id])


@router.post(
    "/books/{book_id}/prepare",
    status_code=202,
    dependencies=[TrustedOrigin, Helper],
    responses=error_responses(401, 403, 404, 503),
)
async def prepare_book(book_id: uuid.UUID, study: Study) -> Response:
    """(Re)make the missing summaries and quiz questions of a book."""
    if not study.available:
        raise api_error(503, "llm_unavailable", "The AI is not available right now.")
    if not await study.request(book_id):
        raise api_error(404, "book_not_found", "No book with this id.")
    return Response(status_code=202)


@router.delete(
    "/books/{book_id}",
    status_code=204,
    dependencies=[TrustedOrigin, Helper],
    responses=error_responses(401, 403, 404),
)
async def remove_book(book_id: uuid.UUID, request: Request, study: Study) -> Response:
    def delete() -> bool:
        with session_scope(study.sessions) as session:
            return delete_textbook(session, book_id)

    if not await run_in_threadpool(delete):
        raise api_error(404, "book_not_found", "No book with this id.")
    await run_in_threadpool(_reload_retrieval, request)
    return Response(status_code=204)
