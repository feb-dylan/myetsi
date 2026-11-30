"""Study material made from a textbook: summaries and quiz questions (per part of a chapter).

A part is a few consecutive pages of one chapter (at most ~3,000 characters), small enough
for one language-model request. The summary and the quiz questions are made once, after a
helper uploads the book, and stored, so a student hears them at once and no AI quota is used
while students study.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, uuid_pk
from app.models.textbook import Textbook


class TextbookPart(Base):
    __tablename__ = "textbook_parts"
    __table_args__ = (UniqueConstraint("textbook_id", "position"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    textbook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    """Order of the part within the book."""
    chapter: Mapped[str | None] = mapped_column(String(300))
    first_page: Mapped[int | None] = mapped_column(Integer)
    last_page: Mapped[int | None] = mapped_column(Integer)
    source_text: Mapped[str] = mapped_column(Text)
    """The book text of this part (the summary and the questions are made only from it)."""
    summary: Mapped[str | None] = mapped_column(Text)
    """Spoken-style summary; None until it has been made."""
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    """pending / ready / failed."""
    model: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = created_at()

    textbook: Mapped[Textbook] = relationship()
    questions: Mapped[list["QuizQuestion"]] = relationship(
        back_populates="part",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="QuizQuestion.position",
    )


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id: Mapped[uuid.UUID] = uuid_pk()
    part_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("textbook_parts.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(JSON)
    """Exactly four answer choices, without letters (the app adds A-D or က-ဃ)."""
    correct_index: Mapped[int] = mapped_column(Integer)
    """0-3."""
    explanation: Mapped[str] = mapped_column(Text)
    """Why the right answer is right (1-2 sentences, from the book)."""
    page: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at()

    part: Mapped[TextbookPart] = relationship(back_populates="questions")
