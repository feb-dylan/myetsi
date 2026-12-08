"""Student study progress and quiz score persistence ("continue where you stopped")."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, updated_at, uuid_pk
from app.models.textbook import Textbook


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    textbook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    chapter: Mapped[str | None] = mapped_column(String(300))
    question_ids: Mapped[list[str]] = mapped_column(JSON)
    current_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    score: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = updated_at()

    textbook: Mapped[Textbook] = relationship()


class StudyProgress(Base):
    __tablename__ = "study_progress"
    __table_args__ = (UniqueConstraint("user_id", "textbook_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    textbook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    chapter: Mapped[str | None] = mapped_column(String(300))
    last_activity: Mapped[str] = mapped_column(
        String(20), default="summary", server_default="summary"
    )
    summary_part_index: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    summary_total_parts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    summary_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false()
    )
    quiz_best_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiz_last_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiz_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiz_attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = updated_at()

    textbook: Mapped[Textbook] = relationship()
