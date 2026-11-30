from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.errors import ErrorCode, ErrorDetail
from app.utils.audio import AudioFormat

__all__ = [
    "ErrorCode",
    "ErrorDetail",
    "SynthesizeRequest",
    "TranscriptionResponse",
    "UploadResponse",
]


class UploadResponse(BaseModel):
    status: Literal["received"]
    format: AudioFormat
    content_type: str
    size_bytes: int


class SynthesizeRequest(BaseModel):
    text: str = Field(max_length=4000)
    """Burmese text, ideally one sentence or a few (see /api/ai/ask `speech_segments`)."""
    language: Literal["my", "en"] = "my"


class TranscriptionResponse(BaseModel):
    text: str
    """Recognized Burmese text (Myanmar Unicode, NFC), syllables joined."""
    syllables: list[str]
    """Raw model output tokens, kept for evaluation."""
    language: Literal["my", "en"]
    status: Literal["completed"]
    duration_seconds: float
    processing_ms: int
    engine: str
