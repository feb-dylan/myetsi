"""Request and response schemas for study progress and quiz score persistence."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.library import QuizQuestionOut


class BookProgressOut(BaseModel):
    book_id: uuid.UUID
    book_title: str
    subject: str | None = None
    language: Literal["my", "en"]
    chapter: str | None = None
    last_activity: Literal["summary", "quiz"]
    summary_part_index: int
    summary_total_parts: int
    summary_completed: bool
    quiz_best_score: int | None = None
    quiz_last_score: int | None = None
    quiz_total: int | None = None
    quiz_attempt_count: int
    active_attempt_id: uuid.UUID | None = None
    active_attempt_index: int | None = None
    active_attempt_score: int | None = None
    active_attempt_total: int | None = None
    updated_at: datetime


class QuizAttemptOut(BaseModel):
    id: uuid.UUID
    book_id: uuid.UUID
    book_title: str
    subject: str | None = None
    language: Literal["my", "en"]
    chapter: str | None = None
    current_index: int
    score: int
    total: int
    started_at: datetime
    finished_at: datetime | None = None
    updated_at: datetime


class ProgressOverviewOut(BaseModel):
    saving: bool
    books: list[BookProgressOut] = Field(default_factory=list)
    quiz_attempts: list[QuizAttemptOut] = Field(default_factory=list)


class SummaryProgressUpdate(BaseModel):
    book_id: uuid.UUID
    chapter: str | None = Field(default=None, max_length=300)
    part_index: int = Field(default=0, ge=0, le=10000)
    total_parts: int = Field(default=0, ge=0, le=10000)
    completed: bool = False


class SummaryProgressResponse(BaseModel):
    saved: bool
    progress: BookProgressOut | None = None


class StartQuizAttemptRequest(BaseModel):
    book_id: uuid.UUID
    chapter: str | None = Field(default=None, max_length=300)
    question_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class StartQuizAttemptResponse(BaseModel):
    saved: bool
    attempt: QuizAttemptOut | None = None
    progress: BookProgressOut | None = None


class UpdateQuizAttemptRequest(BaseModel):
    current_index: int = Field(ge=0, le=50)
    score: int = Field(ge=0, le=50)
    finished: bool = False


class UpdateQuizAttemptResponse(BaseModel):
    attempt: QuizAttemptOut
    progress: BookProgressOut | None = None


class ResumeQuizResponse(BaseModel):
    attempt: QuizAttemptOut
    questions: list[QuizQuestionOut]
