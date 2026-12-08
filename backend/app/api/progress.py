"""Study progress and quiz score persistence endpoints.

Signed-in students (with saving enabled) keep their summary reading position and quiz
scores in SQLite so they can continue where they stopped across sessions.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from app.api.auth import TrustedOrigin, current_account
from app.api.errors import api_error, error_responses
from app.schemas.library import QuizQuestionOut
from app.schemas.progress import (
    BookProgressOut,
    ProgressOverviewOut,
    QuizAttemptOut,
    ResumeQuizResponse,
    StartQuizAttemptRequest,
    StartQuizAttemptResponse,
    SummaryProgressResponse,
    SummaryProgressUpdate,
    UpdateQuizAttemptRequest,
    UpdateQuizAttemptResponse,
)
from app.services.accounts import AccountInfo
from app.services.study_progress import (
    BookNotFoundError,
    BookProgressInfo,
    QuizAttemptInfo,
    StudyProgressService,
)

router = APIRouter(prefix="/api/progress", tags=["progress"])

CurrentAccount = Annotated[AccountInfo, Depends(current_account)]


def get_progress(request: Request) -> StudyProgressService:
    service = getattr(request.app.state, "progress", None)
    if service is not None:
        return service
    study = getattr(request.app.state, "study", None)
    if study is not None and getattr(study, "sessions", None) is not None:
        return StudyProgressService(study.sessions)
    raise api_error(
        503,
        "progress_unavailable",
        "Study progress storage is not available right now.",
    )


Progress = Annotated[StudyProgressService, Depends(get_progress)]


def _to_book_out(info: BookProgressInfo) -> BookProgressOut:
    return BookProgressOut(
        book_id=info.book_id,
        book_title=info.book_title,
        subject=info.subject,
        language=info.language,
        chapter=info.chapter,
        last_activity=info.last_activity,
        summary_part_index=info.summary_part_index,
        summary_total_parts=info.summary_total_parts,
        summary_completed=info.summary_completed,
        quiz_best_score=info.quiz_best_score,
        quiz_last_score=info.quiz_last_score,
        quiz_total=info.quiz_total,
        quiz_attempt_count=info.quiz_attempt_count,
        active_attempt_id=info.active_attempt_id,
        active_attempt_index=info.active_attempt_index,
        active_attempt_score=info.active_attempt_score,
        active_attempt_total=info.active_attempt_total,
        updated_at=info.updated_at,
    )


def _to_attempt_out(info: QuizAttemptInfo) -> QuizAttemptOut:
    return QuizAttemptOut(
        id=info.id,
        book_id=info.book_id,
        book_title=info.book_title,
        subject=info.subject,
        language=info.language,
        chapter=info.chapter,
        current_index=info.current_index,
        score=info.score,
        total=info.total,
        started_at=info.started_at,
        finished_at=info.finished_at,
        updated_at=info.updated_at,
    )


@router.get(
    "",
    response_model=ProgressOverviewOut,
    responses=error_responses(401, 503),
)
async def get_progress_overview(account: CurrentAccount, progress: Progress) -> ProgressOverviewOut:
    overview = await run_in_threadpool(progress.get_overview, account.id)
    return ProgressOverviewOut(
        saving=overview.saving,
        books=[_to_book_out(b) for b in overview.books],
        quiz_attempts=[_to_attempt_out(a) for a in overview.quiz_attempts],
    )


@router.put(
    "/summary",
    response_model=SummaryProgressResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 404, 422, 503),
)
async def save_summary_progress(
    body: SummaryProgressUpdate,
    account: CurrentAccount,
    progress: Progress,
) -> SummaryProgressResponse:
    try:
        saved, item = await run_in_threadpool(
            progress.save_summary_progress,
            account.id,
            book_id=body.book_id,
            chapter=body.chapter,
            part_index=body.part_index,
            total_parts=body.total_parts,
            completed=body.completed,
        )
    except BookNotFoundError:
        raise api_error(404, "book_not_found", "No book with this id.") from None
    return SummaryProgressResponse(saved=saved, progress=_to_book_out(item) if item else None)


@router.post(
    "/quiz/start",
    response_model=StartQuizAttemptResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 404, 422, 503),
)
async def start_quiz_attempt(
    body: StartQuizAttemptRequest,
    account: CurrentAccount,
    progress: Progress,
) -> StartQuizAttemptResponse:
    try:
        saved, attempt, item = await run_in_threadpool(
            progress.start_quiz_attempt,
            account.id,
            book_id=body.book_id,
            chapter=body.chapter,
            question_ids=body.question_ids,
        )
    except BookNotFoundError:
        raise api_error(404, "book_not_found", "No book with this id.") from None
    return StartQuizAttemptResponse(
        saved=saved,
        attempt=_to_attempt_out(attempt) if attempt else None,
        progress=_to_book_out(item) if item else None,
    )


@router.post(
    "/quiz/{attempt_id}/update",
    response_model=UpdateQuizAttemptResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 404, 422, 503),
)
async def update_quiz_attempt(
    attempt_id: uuid.UUID,
    body: UpdateQuizAttemptRequest,
    account: CurrentAccount,
    progress: Progress,
) -> UpdateQuizAttemptResponse:
    updated = await run_in_threadpool(
        progress.update_quiz_attempt,
        account.id,
        attempt_id,
        current_index=body.current_index,
        score=body.score,
        finished=body.finished,
    )
    if updated is None:
        raise api_error(404, "attempt_not_found", "Quiz attempt not found.")
    attempt, item = updated
    return UpdateQuizAttemptResponse(
        attempt=_to_attempt_out(attempt),
        progress=_to_book_out(item) if item else None,
    )


@router.get(
    "/quiz/{attempt_id}/resume",
    response_model=ResumeQuizResponse,
    responses=error_responses(401, 404, 503),
)
async def resume_quiz_attempt(
    attempt_id: uuid.UUID,
    account: CurrentAccount,
    progress: Progress,
) -> ResumeQuizResponse:
    found = await run_in_threadpool(progress.resume_quiz, account.id, attempt_id)
    if found is None:
        raise api_error(404, "attempt_not_found", "Quiz attempt not found.")
    attempt, items = found
    return ResumeQuizResponse(
        attempt=_to_attempt_out(attempt),
        questions=[
            QuizQuestionOut(id=q.id, question=q.question, options=q.options, page=q.page)
            for q in items
        ],
    )
