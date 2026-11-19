from typing import Literal

from pydantic import BaseModel

from app.utils.audio import AudioFormat

ErrorCode = Literal[
    # upload validation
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
]


class UploadResponse(BaseModel):
    status: Literal["received"]
    format: AudioFormat
    content_type: str
    size_bytes: int


class TranscriptionResponse(BaseModel):
    text: str
    """Recognized Burmese text (Myanmar Unicode, NFC), syllables joined."""
    syllables: list[str]
    """Raw model output tokens, kept for evaluation."""
    language: Literal["my"]
    status: Literal["completed"]
    duration_seconds: float
    processing_ms: int
    engine: str


class ErrorDetail(BaseModel):
    """Errors carry a stable `code` so the frontend can show a Burmese message."""

    code: ErrorCode
    message: str
