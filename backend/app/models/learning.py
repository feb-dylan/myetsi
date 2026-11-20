"""Learning history (Phase 7): saved conversations, their messages, and study sessions.

Only text is stored (question transcript / typed text and the tutor's answer). Raw voice
recordings are never stored (plan 4.2 rule 6), so the plan's optional messages.audio_path
column is intentionally left out. Every row belongs to one user; queries must always filter
by the signed-in user's id (authorization), and Supabase adds Row Level Security in Phase 9.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, updated_at, uuid_pk
from app.models.curriculum import Grade, Subject
from app.models.user import User


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_updated", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    """Short title, by default the start of the first question."""
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    """Time of the latest message, so the history list shows recent conversations first."""

    user: Mapped[User] = relationship()
    subject: Mapped[Subject | None] = relationship()
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.position",
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_messages_role"),
        Index("ix_messages_conversation_position", "conversation_id", "position", unique=True),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    """Order within the conversation (0, 1, 2, ...)."""
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    spoken: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    """The student asked by voice (content is the speech-recognition transcript)."""
    grounded: Mapped[bool | None] = mapped_column(Boolean)
    """Assistant only: the answer was based on textbook passages."""
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    """Assistant only: citations as shown to the student [{textbook, chapter, page}], copied
    at answer time so history keeps them even if a textbook is later re-ingested."""
    created_at: Mapped[datetime] = created_at()

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class LearningSession(Base):
    """One study period: from opening the Learning page (or changing subject) until leaving."""

    __tablename__ = "learning_sessions"
    __table_args__ = (Index("ix_learning_sessions_user_started", "user_id", "started_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    grade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("grades.id", ondelete="SET NULL"), index=True
    )
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[datetime] = created_at()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    questions_asked: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    user: Mapped[User] = relationship()
    grade: Mapped[Grade | None] = relationship()
    subject: Mapped[Subject | None] = relationship()
