"""Bodies for /api/students/me, /api/conversations and /api/learning-sessions (Phase 7)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.curriculum import SubjectId
from app.schemas.auth import Account
from app.schemas.conversation import Source

Language = Literal["my", "en"]


class Profile(BaseModel):
    grade: int | None
    default_subject: SubjectId | None
    preferred_language: Language
    speak_answers: bool
    """Read answers aloud with MyanmarTTS."""
    sound_cues: bool
    """Short sounds when recording starts and stops."""
    save_history: bool
    """Save question and answer text to the account (never audio)."""


class StudentResponse(BaseModel):
    user: Account
    profile: Profile


class ProfileUpdate(BaseModel):
    """Only the fields that are sent change. null clears display_name, grade and
    default_subject."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, max_length=300)
    grade: int | None = None
    default_subject: SubjectId | None = None
    preferred_language: Language | None = None
    speak_answers: bool | None = None
    sound_cues: bool | None = None
    save_history: bool | None = None


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(max_length=1024)
    new_password: str = Field(max_length=1024)


class AccountDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(max_length=1024)


# --- history ---


class ConversationSummary(BaseModel):
    id: uuid.UUID
    title: str
    subject: SubjectId | None
    created_at: datetime
    updated_at: datetime
    question_count: int


class ConversationList(BaseModel):
    conversations: list[ConversationSummary]
    total: int


class SavedMessage(BaseModel):
    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    spoken: bool
    """The question was asked by voice (content is the speech-recognition transcript)."""
    grounded: bool | None
    sources: list[Source]
    created_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[SavedMessage]


class NewConversation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: SubjectId | None = None
    title: str | None = Field(default=None, max_length=200)


class StudySession(BaseModel):
    id: uuid.UUID
    grade: int | None
    subject: SubjectId | None
    started_at: datetime
    ended_at: datetime | None
    questions_asked: int


class StudySessionList(BaseModel):
    sessions: list[StudySession]
