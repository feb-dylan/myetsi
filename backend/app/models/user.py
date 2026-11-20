"""Student accounts (Phase 7): users, their profile/preferences, and login sessions.

Own auth (decided 2026-11-20): username + password, Argon2 hash, opaque session token in an
httpOnly cookie. Only the SHA-256 of a session token is stored, so a database leak does not
let anyone log in. Deleting a user deletes everything that belongs to them (ON DELETE CASCADE).
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, updated_at, uuid_pk
from app.models.curriculum import Grade, Subject


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = uuid_pk()
    username: Mapped[str] = mapped_column(String(32), unique=True)
    """Login name, stored lower-case so "Aung" and "aung" are the same account."""
    password_hash: Mapped[str] = mapped_column(String(255))
    """Argon2id hash (includes its own salt and parameters). Never the password itself."""
    display_name: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default="student", server_default="student")
    """"student" or "admin" (admins may manage textbooks later; no admin API yet)."""
    created_at: Mapped[datetime] = created_at()
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    auth_sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class StudentProfile(Base):
    """One per user: learning defaults and accessibility preferences (plan 4.1)."""

    __tablename__ = "student_profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    preferred_language: Mapped[str] = mapped_column(String(10), default="my", server_default="my")
    """UI language: "my" (Burmese) or "en" (dev/test)."""
    grade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("grades.id", ondelete="SET NULL"), index=True
    )
    """The student's grade (plan: education_level)."""
    default_subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), index=True
    )
    # Accessibility / privacy preferences (plan: accessibility_preferences), one column each so
    # they are validated and typed rather than a free-form JSON blob.
    speak_answers: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    """Read answers aloud with MyanmarTTS."""
    sound_cues: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    """Earcons when recording starts/stops."""
    save_history: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    """Save question/answer text to the account. Audio is never stored."""
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    user: Mapped[User] = relationship(back_populates="profile")
    grade: Mapped[Grade | None] = relationship()
    default_subject: Mapped[Subject | None] = relationship()


class AuthSession(Base):
    """A signed-in browser. The cookie holds a random token; only its SHA-256 is stored."""

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="auth_sessions")
