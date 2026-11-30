import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, uuid_pk
from app.models.curriculum import Grade, Subject


class Textbook(Base):
    __tablename__ = "textbooks"

    id: Mapped[uuid.UUID] = uuid_pk()
    grade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("grades.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    author: Mapped[str | None] = mapped_column(String(300))
    edition: Mapped[str | None] = mapped_column(String(100))
    file_path: Mapped[str | None] = mapped_column(String(500))
    """Original file name (for the record); the file itself is not stored by the app."""
    language: Mapped[str] = mapped_column(String(10), default="my")
    source_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    """Hash of the source file, so the same book is never ingested twice."""
    embedding_model: Mapped[str | None] = mapped_column(String(200))
    study_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none")
    """Summaries and quiz: none (not requested) / queued / working / ready / failed."""
    created_at: Mapped[datetime] = created_at()

    grade: Mapped[Grade] = relationship()
    subject: Mapped[Subject] = relationship()
    chunks: Mapped[list["TextbookChunk"]] = relationship(
        back_populates="textbook", cascade="all, delete-orphan", passive_deletes=True
    )


class TextbookChunk(Base):
    __tablename__ = "textbook_chunks"
    __table_args__ = (Index("ix_textbook_chunks_textbook_page", "textbook_id", "page_number"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    textbook_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("textbooks.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    """Order of the chunk within the book."""
    chapter: Mapped[str | None] = mapped_column(String(300))
    page_number: Mapped[int | None] = mapped_column(Integer)
    """Printed page number (PDF page index + the book's page offset)."""
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    """float32 vector, L2-normalized (384 values for e5-small). In Supabase this column
    becomes pgvector `vector(384)` (Phase 9) so search can run in the database."""

    textbook: Mapped[Textbook] = relationship(back_populates="chunks")
