from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.curriculum import SubjectId

# Hard caps for request size. AITutorService trims history further (settings).
MAX_HISTORY_ITEMS = 20
MAX_MESSAGE_CHARS = 4000


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=MAX_MESSAGE_CHARS)


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_MESSAGE_CHARS)
    """Burmese question (Myanmar Unicode), typed or transcribed."""
    grade: int
    subject: SubjectId
    conversation_id: UUID | None = None
    """Guests: created by the browser and echoed back. Signed-in students: the saved
    conversation to add to (ignored if it is not theirs)."""
    history: list[HistoryMessage] = Field(default_factory=list, max_length=MAX_HISTORY_ITEMS)
    """Earlier turns of this conversation, oldest first, kept in the browser."""
    spoken: bool = False
    """The question came from speech recognition (may contain recognition errors)."""

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "question": "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ။",
                    "grade": 12,
                    "subject": "biology",
                    "conversation_id": "6f1c2a52-8d6e-4b0e-9a57-0c4f1e2b7d10",
                    "history": [],
                }
            ]
        }
    }


class Source(BaseModel):
    """A textbook passage the answer used. Taken from the database, never from the model."""

    textbook: str
    chapter: str | None = None
    page: int | None = None


class AskResponse(BaseModel):
    answer: str
    """Burmese answer, plain text for listening (no Markdown)."""
    status: Literal["completed"]
    conversation_id: UUID | None
    saved: bool = False
    """The question and answer were saved to the signed-in student's history."""
    grounded: bool
    """True only when the answer used retrieved textbook passages. False until Phase 6."""
    sources: list[Source]
    truncated: bool
    """The answer was cut at its last full sentence because it hit the length limit."""
    model: str
    latency_ms: int
    prompt_version: str
    speech_segments: list[str]
    """The answer prepared for text-to-speech and split into short segments (about one
    sentence each). Send them to /api/speech/synthesize in order."""


class SubjectInfo(BaseModel):
    id: SubjectId
    name_en: str
    name_my: str
    textbooks: list[str] = []
    """Titles of the textbooks the tutor can use for this subject (Grade 12)."""


class CurriculumResponse(BaseModel):
    grades: list[int]
    subjects: list[SubjectInfo]
