"""Error body shared by every endpoint: {"detail": {"code": ..., "message": ...}}.

`code` is stable so the frontend can show a Burmese message; `message` is English, for
developers only.
"""

from typing import Literal

from pydantic import BaseModel

ErrorCode = Literal[
    # request validation (any endpoint)
    "invalid_request",
    # audio upload validation
    "unsupported_type",
    "content_mismatch",
    "too_large",
    "empty",
    # transcription
    "decode_failed",
    "too_long",
    "too_short",
    "no_speech",
    "asr_unavailable",
    "transcription_failed",
    # text-to-speech
    "empty_text",
    "text_too_long",
    "nothing_to_say",
    "tts_unavailable",
    "synthesis_failed",
    # learning session (WebSocket)
    "bad_message",
    "session_not_started",
    "cancelled",
    # AI tutor: input
    "empty_question",
    "question_too_long",
    "unsupported_grade",
    "unsupported_subject",
    # AI tutor: limits and model
    "rate_limited",
    "llm_rate_limited",
    "llm_unavailable",
    "llm_timeout",
    "llm_bad_response",
    "llm_failed",
]


class ErrorDetail(BaseModel):
    """Errors carry a stable `code` so the frontend can show a Burmese message."""

    code: ErrorCode
    message: str


class ErrorResponse(BaseModel):
    detail: ErrorDetail
