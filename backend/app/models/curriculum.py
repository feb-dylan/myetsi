import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, uuid_pk


class Grade(Base):
    __tablename__ = "grades"

    id: Mapped[uuid.UUID] = uuid_pk()
    level: Mapped[int] = mapped_column(unique=True)
    """School grade number, e.g. 12."""
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))

    subjects: Mapped[list["Subject"]] = relationship(back_populates="grade")


class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("grade_id", "code"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    grade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("grades.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(40))
    """Stable id used by the API, e.g. "biology" (app.core.curriculum.SubjectId)."""
    name: Mapped[str] = mapped_column(String(100))
    name_my: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))

    grade: Mapped[Grade] = relationship(back_populates="subjects")
