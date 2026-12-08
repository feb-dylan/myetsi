"""Study progress and quiz attempt persistence ("continue where you stopped").

Only signed-in students with "Save my history" enabled are stored in SQLite. Every query
is scoped to the signed-in user's id so another student's attempt id behaves like 404.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.models import (
    QuizAttempt,
    QuizQuestion,
    StudentProfile,
    StudyProgress,
    Textbook,
)
from app.models.base import utcnow
from app.services.accounts import as_utc
from app.services.study_material import QuizItem

MAX_ATTEMPTS = 50


@dataclass(frozen=True)
class BookProgressInfo:
    book_id: uuid.UUID
    book_title: str
    subject: str | None
    language: Literal["my", "en"]
    chapter: str | None
    last_activity: Literal["summary", "quiz"]
    summary_part_index: int
    summary_total_parts: int
    summary_completed: bool
    quiz_best_score: int | None
    quiz_last_score: int | None
    quiz_total: int | None
    quiz_attempt_count: int
    active_attempt_id: uuid.UUID | None
    active_attempt_index: int | None
    active_attempt_score: int | None
    active_attempt_total: int | None
    updated_at: datetime


@dataclass(frozen=True)
class QuizAttemptInfo:
    id: uuid.UUID
    book_id: uuid.UUID
    book_title: str
    subject: str | None
    language: Literal["my", "en"]
    chapter: str | None
    current_index: int
    score: int
    total: int
    started_at: datetime
    finished_at: datetime | None
    updated_at: datetime


@dataclass(frozen=True)
class ProgressOverview:
    saving: bool
    books: list[BookProgressInfo]
    quiz_attempts: list[QuizAttemptInfo]


def _lang(code: str | None) -> Literal["my", "en"]:
    return "en" if code == "en" else "my"


def _activity(value: str | None) -> Literal["summary", "quiz"]:
    return "quiz" if value == "quiz" else "summary"


class BookNotFoundError(Exception):
    pass


class StudyProgressService:
    def __init__(self, sessions: sessionmaker[Session], *, clock: Callable[[], datetime] = utcnow):
        self._sessions = sessions
        self._clock = clock

    @staticmethod
    def _saving_enabled(session: Session, user_id: uuid.UUID) -> bool:
        enabled = session.scalar(
            select(StudentProfile.save_history).where(StudentProfile.user_id == user_id)
        )
        return bool(enabled)

    @staticmethod
    def _book_info(row: StudyProgress, active: QuizAttempt | None = None) -> BookProgressInfo:
        book = row.textbook
        return BookProgressInfo(
            book_id=row.textbook_id,
            book_title=book.title,
            subject=book.subject.code if book.subject else None,
            language=_lang(book.language),
            chapter=row.chapter,
            last_activity=_activity(row.last_activity),
            summary_part_index=row.summary_part_index,
            summary_total_parts=row.summary_total_parts,
            summary_completed=row.summary_completed,
            quiz_best_score=row.quiz_best_score,
            quiz_last_score=row.quiz_last_score,
            quiz_total=row.quiz_total,
            quiz_attempt_count=row.quiz_attempt_count,
            active_attempt_id=active.id if active else None,
            active_attempt_index=active.current_index if active else None,
            active_attempt_score=active.score if active else None,
            active_attempt_total=active.total if active else None,
            updated_at=as_utc(row.updated_at),
        )

    @staticmethod
    def _attempt_info(row: QuizAttempt) -> QuizAttemptInfo:
        book = row.textbook
        return QuizAttemptInfo(
            id=row.id,
            book_id=row.textbook_id,
            book_title=book.title,
            subject=book.subject.code if book.subject else None,
            language=_lang(book.language),
            chapter=row.chapter,
            current_index=row.current_index,
            score=row.score,
            total=row.total,
            started_at=as_utc(row.started_at),
            finished_at=as_utc(row.finished_at) if row.finished_at else None,
            updated_at=as_utc(row.updated_at),
        )

    @staticmethod
    def _latest_active_attempts(
        session: Session, user_id: uuid.UUID
    ) -> dict[uuid.UUID, QuizAttempt]:
        rows = session.scalars(
            select(QuizAttempt)
            .where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.finished_at.is_(None),
                QuizAttempt.current_index < QuizAttempt.total,
            )
            .order_by(QuizAttempt.updated_at.desc())
        ).all()
        by_book: dict[uuid.UUID, QuizAttempt] = {}
        for row in rows:
            by_book.setdefault(row.textbook_id, row)
        return by_book

    def get_overview(self, user_id: uuid.UUID, *, limit: int = 20) -> ProgressOverview:
        limit = max(1, min(limit, MAX_ATTEMPTS))
        with self._sessions() as session:
            saving = self._saving_enabled(session, user_id)
            if not saving:
                return ProgressOverview(saving=False, books=[], quiz_attempts=[])
            active_by_book = self._latest_active_attempts(session, user_id)
            progress_rows = session.scalars(
                select(StudyProgress)
                .options(selectinload(StudyProgress.textbook).selectinload(Textbook.subject))
                .where(StudyProgress.user_id == user_id)
                .order_by(StudyProgress.updated_at.desc())
            ).all()
            attempt_rows = session.scalars(
                select(QuizAttempt)
                .options(selectinload(QuizAttempt.textbook).selectinload(Textbook.subject))
                .where(QuizAttempt.user_id == user_id)
                .order_by(QuizAttempt.started_at.desc(), QuizAttempt.id)
                .limit(limit)
            ).all()
            return ProgressOverview(
                saving=saving,
                books=[
                    self._book_info(row, active_by_book.get(row.textbook_id))
                    for row in progress_rows
                ],
                quiz_attempts=[self._attempt_info(row) for row in attempt_rows],
            )

    def save_summary_progress(
        self,
        user_id: uuid.UUID,
        *,
        book_id: uuid.UUID,
        chapter: str | None,
        part_index: int,
        total_parts: int,
        completed: bool,
    ) -> tuple[bool, BookProgressInfo | None]:
        with self._sessions() as session:
            book = session.scalar(
                select(Textbook)
                .options(selectinload(Textbook.subject))
                .where(Textbook.id == book_id)
            )
            if book is None:
                raise BookNotFoundError()
            if not self._saving_enabled(session, user_id):
                return False, None
            now = self._clock()
            row = session.scalar(
                select(StudyProgress)
                .options(selectinload(StudyProgress.textbook).selectinload(Textbook.subject))
                .where(
                    StudyProgress.user_id == user_id,
                    StudyProgress.textbook_id == book_id,
                )
            )
            clamped_total = max(0, total_parts)
            clamped_index = (
                min(max(0, part_index), max(0, clamped_total - 1)) if clamped_total else 0
            )
            if row is None:
                row = StudyProgress(
                    user_id=user_id,
                    textbook_id=book_id,
                    chapter=chapter,
                    last_activity="summary",
                    summary_part_index=clamped_index,
                    summary_total_parts=clamped_total,
                    summary_completed=completed,
                    updated_at=now,
                )
                row.textbook = book
                session.add(row)
            else:
                row.chapter = chapter
                row.last_activity = "summary"
                row.summary_part_index = clamped_index
                row.summary_total_parts = clamped_total
                row.summary_completed = bool(row.summary_completed or completed)
                row.updated_at = now
            active = self._latest_active_attempts(session, user_id).get(book_id)
            session.commit()
            return True, self._book_info(row, active)

    def start_quiz_attempt(
        self,
        user_id: uuid.UUID,
        *,
        book_id: uuid.UUID,
        chapter: str | None,
        question_ids: list[uuid.UUID],
    ) -> tuple[bool, QuizAttemptInfo | None, BookProgressInfo | None]:
        with self._sessions() as session:
            book = session.scalar(
                select(Textbook)
                .options(selectinload(Textbook.subject))
                .where(Textbook.id == book_id)
            )
            if book is None:
                raise BookNotFoundError()
            if not self._saving_enabled(session, user_id):
                return False, None, None
            now = self._clock()
            ids_str = [str(qid) for qid in question_ids]
            attempt = QuizAttempt(
                user_id=user_id,
                textbook_id=book_id,
                chapter=chapter,
                question_ids=ids_str,
                current_index=0,
                score=0,
                total=len(ids_str),
                started_at=now,
                updated_at=now,
            )
            attempt.textbook = book
            session.add(attempt)

            progress = session.scalar(
                select(StudyProgress)
                .options(selectinload(StudyProgress.textbook).selectinload(Textbook.subject))
                .where(
                    StudyProgress.user_id == user_id,
                    StudyProgress.textbook_id == book_id,
                )
            )
            if progress is None:
                progress = StudyProgress(
                    user_id=user_id,
                    textbook_id=book_id,
                    chapter=chapter,
                    last_activity="quiz",
                    updated_at=now,
                )
                progress.textbook = book
                session.add(progress)
            else:
                progress.chapter = chapter
                progress.last_activity = "quiz"
                progress.updated_at = now

            session.flush()
            info_attempt = self._attempt_info(attempt)
            info_progress = self._book_info(progress, attempt)
            session.commit()
            return True, info_attempt, info_progress

    def update_quiz_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        *,
        current_index: int,
        score: int,
        finished: bool,
    ) -> tuple[QuizAttemptInfo, BookProgressInfo | None] | None:
        with self._sessions() as session:
            if not self._saving_enabled(session, user_id):
                return None
            attempt = session.scalar(
                select(QuizAttempt)
                .options(selectinload(QuizAttempt.textbook).selectinload(Textbook.subject))
                .where(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user_id)
            )
            if attempt is None:
                return None

            now = self._clock()
            was_finished = attempt.finished_at is not None
            if not was_finished:
                clamped_index = max(0, min(current_index, attempt.total))
                if finished:
                    clamped_index = attempt.total
                attempt.current_index = clamped_index
                attempt.score = max(0, min(score, clamped_index))
                attempt.updated_at = now
                if finished:
                    attempt.finished_at = now

            progress = session.scalar(
                select(StudyProgress)
                .options(selectinload(StudyProgress.textbook).selectinload(Textbook.subject))
                .where(
                    StudyProgress.user_id == user_id,
                    StudyProgress.textbook_id == attempt.textbook_id,
                )
            )
            if progress is None:
                progress = StudyProgress(
                    user_id=user_id,
                    textbook_id=attempt.textbook_id,
                    chapter=attempt.chapter,
                    last_activity="quiz",
                    updated_at=now,
                )
                progress.textbook = attempt.textbook
                session.add(progress)
            else:
                progress.chapter = attempt.chapter
                progress.last_activity = "quiz"
                progress.updated_at = now

            if finished:
                progress.quiz_last_score = attempt.score
                progress.quiz_total = attempt.total
                progress.quiz_best_score = max(progress.quiz_best_score or 0, attempt.score)
                if not was_finished:
                    progress.quiz_attempt_count += 1

            active = None if attempt.finished_at is not None else attempt
            info_attempt = self._attempt_info(attempt)
            info_progress = self._book_info(progress, active)
            session.commit()
            return info_attempt, info_progress

    def resume_quiz(
        self, user_id: uuid.UUID, attempt_id: uuid.UUID
    ) -> tuple[QuizAttemptInfo, list[QuizItem]] | None:
        with self._sessions() as session:
            attempt = session.scalar(
                select(QuizAttempt)
                .options(selectinload(QuizAttempt.textbook).selectinload(Textbook.subject))
                .where(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user_id)
            )
            if attempt is None:
                return None
            uuids: list[uuid.UUID] = []
            for raw in attempt.question_ids or []:
                try:
                    uuids.append(uuid.UUID(str(raw)))
                except ValueError:
                    continue
            rows = (
                session.scalars(select(QuizQuestion).where(QuizQuestion.id.in_(uuids))).all()
                if uuids
                else []
            )
            by_id = {q.id: q for q in rows}
            ordered = [
                QuizItem(
                    id=q.id,
                    question=q.question,
                    options=list(q.options),
                    page=q.page,
                )
                for qid in uuids
                if (q := by_id.get(qid)) is not None
            ]
            return self._attempt_info(attempt), ordered

    def delete_for_user(self, user_id: uuid.UUID) -> None:
        with self._sessions() as session:
            session.execute(delete(QuizAttempt).where(QuizAttempt.user_id == user_id))
            session.execute(delete(StudyProgress).where(StudyProgress.user_id == user_id))
            session.commit()
