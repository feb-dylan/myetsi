"""StudyMaterialService: textbook -> parts -> summaries and quiz questions (made once).

After a helper uploads a book (or asks for it again), the book is queued. One background
worker splits it into parts and makes each part's summary and quiz questions with one
language-model request. It shares the app-wide AI limit with students (it waits its turn)
and leaves a gap between requests, so students can still ask questions while a book is
being prepared. Work is saved part by part: after a restart it continues where it stopped.

Reading study material (summaries, questions, answer checks) never calls the AI.
"""

import asyncio
import json
import logging
import random
import re
import time
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.rate_limit import SlidingWindowLimiter
from app.models import Grade, QuizQuestion, Subject, Textbook, TextbookChunk, TextbookPart
from app.services.ai_tutor import to_spoken_text
from app.services.llm.base import ChatMessage, LanguageModel, LLMError, LLMRateLimitedError
from app.services.study_prompts import (
    QUESTIONS_PER_PART,
    STUDY_PROMPT_VERSION,
    build_study_messages,
)

logger = logging.getLogger(__name__)

#: A part is at most this many characters of book text (one AI request each).
PART_MAX_CHARS = 3000
MAX_ATTEMPTS = 3
GLOBAL_KEY = "*"  # same key as the tutor's app-wide limit (app.api.conversation)


# --- Splitting a book into parts ----------------------------------------------------------


@dataclass
class PartDraft:
    chapter: str | None
    first_page: int | None
    last_page: int | None
    texts: list[str] = field(default_factory=list)

    @property
    def size(self) -> int:
        return sum(len(t) + 1 for t in self.texts)


def split_into_parts(
    chunks: list[tuple[str | None, int | None, str]], max_chars: int = PART_MAX_CHARS
) -> list[PartDraft]:
    """Group consecutive chunks (chapter, page, text) of the same chapter into parts of at
    most `max_chars`. A part never spans two chapters."""
    parts: list[PartDraft] = []
    for chapter, page, text in chunks:
        current = parts[-1] if parts else None
        if (
            current is None
            or current.chapter != chapter
            or current.size + len(text) + 1 > max_chars
        ):
            current = PartDraft(chapter, page, page)
            parts.append(current)
        current.texts.append(text)
        if page is not None:
            current.first_page = page if current.first_page is None else current.first_page
            current.last_page = page
    return parts


def page_range(first: int | None, last: int | None) -> str:
    if first is None:
        return ""
    return str(first) if last in (None, first) else f"{first}-{last}"


# --- Parsing the model's reply ------------------------------------------------------------

_LEADING_LABEL = re.compile(r"^\s*(?:\(?[A-Da-d1-4က-ဃ]\s*[.)\]:။]|\([A-Da-d1-4]\))\s*")


@dataclass(frozen=True)
class ParsedQuestion:
    question: str
    options: list[str]
    correct_index: int
    explanation: str


@dataclass(frozen=True)
class ParsedStudy:
    summary: str
    questions: list[ParsedQuestion]


def _clean(text: object) -> str:
    if not isinstance(text, str):
        return ""
    return to_spoken_text(unicodedata.normalize("NFC", text)).strip()


def _parse_question(raw: object) -> ParsedQuestion | None:
    if not isinstance(raw, dict):
        return None
    question = _clean(raw.get("question"))
    options_raw = raw.get("options")
    if not question or not isinstance(options_raw, list) or len(options_raw) != 4:
        return None
    options = [_LEADING_LABEL.sub("", _clean(o)).strip() for o in options_raw]
    if any(not o for o in options) or len({o.casefold() for o in options}) != 4:
        return None
    answer = raw.get("answer")
    if isinstance(answer, str) and answer.strip().isdigit():
        answer = int(answer.strip())
    if not isinstance(answer, int) or isinstance(answer, bool) or not 1 <= answer <= 4:
        return None
    explanation = _clean(raw.get("explanation"))
    if not explanation:
        return None
    return ParsedQuestion(question, options, answer - 1, explanation)


def parse_study_reply(text: str) -> ParsedStudy | None:
    """The model's JSON reply -> summary and valid questions. None if there is no usable
    summary. Invalid questions are dropped (never shown to students)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    summary = _clean(data.get("summary"))
    if not summary:
        return None
    raw_questions = data.get("questions")
    questions = [
        q
        for q in (
            _parse_question(r) for r in (raw_questions if isinstance(raw_questions, list) else [])
        )
        if q is not None
    ][:QUESTIONS_PER_PART]
    return ParsedStudy(summary, questions)


def shuffle_options(question: ParsedQuestion, seed: str) -> ParsedQuestion:
    """Models tend to put the right answer in the same place (often second): shuffle the
    options so the right letter varies. Seeded, so the order is the same every time."""
    order = list(range(4))
    random.Random(seed).shuffle(order)
    return ParsedQuestion(
        question.question,
        [question.options[i] for i in order],
        order.index(question.correct_index),
        question.explanation,
    )


# --- Reading study material ---------------------------------------------------------------


@dataclass(frozen=True)
class PartInfo:
    id: uuid.UUID
    position: int
    chapter: str | None
    first_page: int | None
    last_page: int | None
    status: str
    questions: int


@dataclass(frozen=True)
class BookInfo:
    id: uuid.UUID
    title: str
    grade: int
    subject: str
    language: str
    status: str
    parts: list[PartInfo]

    @property
    def parts_ready(self) -> int:
        return sum(p.status == "ready" for p in self.parts)

    @property
    def chapters(self) -> list[str | None]:
        seen: list[str | None] = []
        for p in self.parts:
            if p.chapter not in seen:
                seen.append(p.chapter)
        return seen


@dataclass(frozen=True)
class SummaryPart:
    id: uuid.UUID
    position: int
    chapter: str | None
    first_page: int | None
    last_page: int | None
    summary: str


@dataclass(frozen=True)
class QuizItem:
    id: uuid.UUID
    question: str
    options: list[str]
    page: int | None


@dataclass(frozen=True)
class QuizCheck:
    correct: bool
    correct_index: int
    correct_option: str
    explanation: str
    page: int | None
    language: str
    last_page: int | None = None
    """The question comes from pages page..last_page (one part of the book)."""


# --- Service ------------------------------------------------------------------------------


class StudyMaterialService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        model: LanguageModel | None,
        *,
        overall_limit: SlidingWindowLimiter | None = None,
        seconds_between_requests: float = 12.0,
        max_tokens: int = 2500,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] = asyncio.sleep,
    ):
        self.sessions = sessions
        self.model = model
        self.overall_limit = overall_limit
        self.gap = seconds_between_requests
        self.max_tokens = max_tokens
        self._clock = clock
        self._sleep = sleep
        self._last_request = -1e9
        self._queue: asyncio.Queue[uuid.UUID] | None = None
        self._worker: asyncio.Task[None] | None = None

    # -- queue --

    async def start(self) -> None:
        """Start the background worker and resume books left unfinished by a restart."""
        if self.model is None or self._worker is not None:
            return
        self._queue = asyncio.Queue()
        self._worker = asyncio.create_task(self._run())
        for book_id in await run_in_threadpool(self._unfinished):
            self._queue.put_nowait(book_id)

    async def stop(self) -> None:
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.cancel()
            try:
                await worker
            except (asyncio.CancelledError, Exception):
                pass

    @property
    def available(self) -> bool:
        return self.model is not None

    def _unfinished(self) -> list[uuid.UUID]:
        with self.sessions() as session:
            return list(
                session.scalars(
                    select(Textbook.id).where(Textbook.study_status.in_(("queued", "working")))
                )
            )

    async def request(self, book_id: uuid.UUID) -> bool:
        """Queue a book for summaries and quiz questions. False if the book is unknown."""
        if not await run_in_threadpool(self._set_status, book_id, "queued"):
            return False
        await run_in_threadpool(self._ensure_parts, book_id, False)  # chapters show at once
        if self._queue is not None:
            self._queue.put_nowait(book_id)
        return True

    def _set_status(self, book_id: uuid.UUID, status: str) -> bool:
        with self.sessions.begin() as session:
            book = session.get(Textbook, book_id)
            if book is None:
                return False
            book.study_status = status
            return True

    async def _run(self) -> None:
        assert self._queue is not None
        while True:
            book_id = await self._queue.get()
            try:
                await self.prepare(book_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("preparing study material failed for %s", book_id)
                await run_in_threadpool(self._set_status, book_id, "failed")

    # -- making the material --

    def _ensure_parts(
        self, book_id: uuid.UUID, start: bool = True
    ) -> tuple[str, str, list[uuid.UUID]] | None:
        """Create the book's parts if needed. Returns (title, language, ids still to do).
        `start`: also mark the book as being worked on."""
        with self.sessions.begin() as session:
            book = session.get(Textbook, book_id)
            if book is None:
                return None
            existing = list(
                session.scalars(
                    select(TextbookPart)
                    .where(TextbookPart.textbook_id == book_id)
                    .order_by(TextbookPart.position)
                )
            )
            if not existing:
                rows = session.execute(
                    select(TextbookChunk.chapter, TextbookChunk.page_number, TextbookChunk.content)
                    .where(TextbookChunk.textbook_id == book_id)
                    .order_by(TextbookChunk.position)
                ).all()
                for i, draft in enumerate(split_into_parts([tuple(r) for r in rows])):
                    part = TextbookPart(
                        textbook_id=book_id,
                        position=i,
                        chapter=draft.chapter,
                        first_page=draft.first_page,
                        last_page=draft.last_page,
                        source_text="\n".join(draft.texts),
                    )
                    session.add(part)
                    existing.append(part)
                session.flush()
            if start:
                book.study_status = "working"
            todo = [p.id for p in existing if p.status != "ready"]
            return book.title, book.language or "my", todo

    async def _wait_turn(self) -> None:
        """Keep a gap between our requests and stay under the app-wide AI limit."""
        while True:
            wait = self._last_request + self.gap - self._clock()
            if self.overall_limit is not None:
                wait = max(wait, self.overall_limit.retry_after(GLOBAL_KEY) or 0.0)
            if wait <= 0:
                break
            await self._sleep(wait + 0.2)
        if self.overall_limit is not None:
            self.overall_limit.hit(GLOBAL_KEY)
        self._last_request = self._clock()

    def _load_part(self, part_id: uuid.UUID) -> tuple[str | None, str, str]:
        with self.sessions() as session:
            part = session.get(TextbookPart, part_id)
            assert part is not None
            return part.chapter, page_range(part.first_page, part.last_page), part.source_text

    def _save_part(self, part_id: uuid.UUID, study: ParsedStudy | None, model: str) -> None:
        with self.sessions.begin() as session:
            part = session.get(TextbookPart, part_id)
            if part is None:  # the book was deleted meanwhile
                return
            if study is None:
                part.status = "failed"
                return
            part.summary = study.summary
            part.status = "ready"
            part.model = model
            part.prompt_version = STUDY_PROMPT_VERSION
            for old in list(part.questions):
                session.delete(old)
            for i, parsed in enumerate(study.questions):
                q = shuffle_options(parsed, f"{part.id}:{i}")
                session.add(
                    QuizQuestion(
                        part_id=part.id,
                        position=i,
                        question=q.question,
                        options=q.options,
                        correct_index=q.correct_index,
                        explanation=q.explanation,
                        page=part.first_page,
                    )
                )

    def _finish(self, book_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            book = session.get(Textbook, book_id)
            if book is None:
                return
            statuses = session.scalars(
                select(TextbookPart.status).where(TextbookPart.textbook_id == book_id)
            ).all()
            book.study_status = "ready" if "ready" in statuses else "failed"

    async def _make_part(self, title: str, language: str, part_id: uuid.UUID) -> None:
        assert self.model is not None
        chapter, pages, text = await run_in_threadpool(self._load_part, part_id)
        system, user = build_study_messages(
            title=title, chapter=chapter, pages=pages, text=text, language=language
        )
        messages = [ChatMessage("system", system), ChatMessage("user", user)]
        study: ParsedStudy | None = None
        model_name = ""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            await self._wait_turn()
            try:
                completion = await self.model.complete(
                    messages, max_tokens=self.max_tokens, temperature=0.2
                )
            except LLMRateLimitedError as exc:
                await self._sleep(exc.retry_after_seconds or 30)
                continue
            except LLMError as exc:
                logger.warning("study part %s attempt %d: %s", part_id, attempt, exc.code)
                continue
            model_name = completion.model
            study = parse_study_reply(completion.text)
            if study is not None and study.questions:
                break
            logger.warning("study part %s attempt %d: unusable reply", part_id, attempt)
        await run_in_threadpool(self._save_part, part_id, study, model_name)

    async def prepare(self, book_id: uuid.UUID) -> None:
        """Make the missing summaries and questions of one book (resumable)."""
        if self.model is None:
            return
        ensured = await run_in_threadpool(self._ensure_parts, book_id)
        if ensured is None:
            return
        title, language, todo = ensured
        logger.info("preparing study material: book %s, %d parts to do", book_id, len(todo))
        for part_id in todo:
            await self._make_part(title, language, part_id)
        await run_in_threadpool(self._finish, book_id)
        logger.info("study material ready: book %s", book_id)

    # -- reading (no AI) --

    def list_books(self, grade: int | None = None, subject: str | None = None) -> list[BookInfo]:
        with self.sessions() as session:
            query = (
                select(Textbook, Grade.level, Subject.code)
                .join(Grade, Textbook.grade_id == Grade.id)
                .join(Subject, Textbook.subject_id == Subject.id)
                .order_by(Textbook.language, Textbook.title)
            )
            if grade is not None:
                query = query.where(Grade.level == grade)
            if subject is not None:
                query = query.where(Subject.code == subject)
            books = session.execute(query).all()
            result = []
            for book, level, code in books:
                parts = session.scalars(
                    select(TextbookPart)
                    .where(TextbookPart.textbook_id == book.id)
                    .options(selectinload(TextbookPart.questions))
                    .order_by(TextbookPart.position)
                ).all()
                result.append(
                    BookInfo(
                        id=book.id,
                        title=book.title,
                        grade=level,
                        subject=code,
                        language=book.language or "my",
                        status=book.study_status,
                        parts=[
                            PartInfo(
                                p.id,
                                p.position,
                                p.chapter,
                                p.first_page,
                                p.last_page,
                                p.status,
                                len(p.questions),
                            )
                            for p in parts
                        ],
                    )
                )
            return result

    def book_language(self, book_id: uuid.UUID) -> str | None:
        with self.sessions() as session:
            book = session.get(Textbook, book_id)
            return None if book is None else (book.language or "my")

    def summary(self, book_id: uuid.UUID, chapter: str | None) -> list[SummaryPart]:
        """Ready summaries of one chapter (or the whole book when chapter is None)."""
        with self.sessions() as session:
            query = (
                select(TextbookPart)
                .where(TextbookPart.textbook_id == book_id, TextbookPart.status == "ready")
                .order_by(TextbookPart.position)
            )
            if chapter is not None:
                query = query.where(TextbookPart.chapter == chapter)
            return [
                SummaryPart(p.id, p.position, p.chapter, p.first_page, p.last_page, p.summary or "")
                for p in session.scalars(query)
            ]

    def quiz(
        self,
        book_id: uuid.UUID,
        chapter: str | None,
        count: int,
        rng: random.Random | None = None,
    ) -> list[QuizItem]:
        """Up to `count` questions from one chapter (or the whole book), in random order,
        without the answers."""
        with self.sessions() as session:
            query = (
                select(QuizQuestion)
                .join(TextbookPart, QuizQuestion.part_id == TextbookPart.id)
                .where(TextbookPart.textbook_id == book_id)
                .order_by(TextbookPart.position, QuizQuestion.position)
            )
            if chapter is not None:
                query = query.where(TextbookPart.chapter == chapter)
            questions = list(session.scalars(query))
        (rng or random).shuffle(questions)
        return [QuizItem(q.id, q.question, list(q.options), q.page) for q in questions[:count]]

    def check(self, question_id: uuid.UUID, index: int) -> QuizCheck | None:
        with self.sessions() as session:
            row = session.execute(
                select(QuizQuestion, Textbook.language, TextbookPart.last_page)
                .join(TextbookPart, QuizQuestion.part_id == TextbookPart.id)
                .join(Textbook, TextbookPart.textbook_id == Textbook.id)
                .where(QuizQuestion.id == question_id)
            ).first()
            if row is None:
                return None
            q, language, last_page = row
            return QuizCheck(
                correct=index == q.correct_index,
                correct_index=q.correct_index,
                correct_option=q.options[q.correct_index],
                explanation=q.explanation,
                page=q.page,
                language=language or "my",
                last_page=last_page,
            )

    def options_of(self, question_id: uuid.UUID) -> tuple[list[str], str] | None:
        """(options, book language) for understanding a spoken or typed answer."""
        with self.sessions() as session:
            row = session.execute(
                select(QuizQuestion.options, Textbook.language)
                .join(TextbookPart, QuizQuestion.part_id == TextbookPart.id)
                .join(Textbook, TextbookPart.textbook_id == Textbook.id)
                .where(QuizQuestion.id == question_id)
            ).first()
            return None if row is None else (list(row[0]), row[1] or "my")
