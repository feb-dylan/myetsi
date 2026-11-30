"""Library API: textbooks, their summaries and quiz questions."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

StudyStatus = Literal["none", "queued", "working", "ready", "failed"]


class Chapter(BaseModel):
    name: str | None
    parts: int
    parts_ready: int
    questions: int


class Book(BaseModel):
    id: uuid.UUID
    title: str
    grade: int
    subject: str
    language: Literal["my", "en"]
    status: StudyStatus
    """Summaries and quiz: none / queued / working / ready / failed."""
    parts_total: int
    parts_ready: int
    chapters: list[Chapter]


class BooksResponse(BaseModel):
    books: list[Book]
    can_manage: bool
    """The signed-in account may upload and delete books (helpers)."""


class SummaryPartOut(BaseModel):
    id: uuid.UUID
    chapter: str | None
    first_page: int | None
    last_page: int | None
    summary: str
    segments: list[str]
    """The summary split into short pieces for the voice (one request each)."""


class SummaryResponse(BaseModel):
    book_id: uuid.UUID
    title: str
    language: Literal["my", "en"]
    parts: list[SummaryPartOut]


class QuizQuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    options: list[str]
    page: int | None


class QuizResponse(BaseModel):
    book_id: uuid.UUID
    title: str
    language: Literal["my", "en"]
    questions: list[QuizQuestionOut]


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int | None = Field(default=None, ge=0, le=3)
    """The chosen option (0-3), from a button or keys 1-4."""
    text: str | None = Field(default=None, max_length=300)
    """A spoken (transcribed) or typed answer; the server works out which option it means."""

    @model_validator(mode="after")
    def one_of(self) -> "AnswerRequest":
        if (self.index is None) == (self.text is None):
            raise ValueError("Send either index or text.")
        return self


class AnswerResponse(BaseModel):
    understood: bool
    """False: the spoken or typed answer did not clearly name one option (ask again)."""
    chosen_index: int | None = None
    correct: bool | None = None
    correct_index: int | None = None
    correct_option: str | None = None
    explanation: str | None = None
    page: int | None = None
    """First page of the part of the book the question comes from."""
    last_page: int | None = None
    """Last page of that part (equal to `page` when it is one page)."""
