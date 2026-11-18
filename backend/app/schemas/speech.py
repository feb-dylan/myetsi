from typing import Literal

from pydantic import BaseModel

from app.utils.audio import AudioFormat


class UploadResponse(BaseModel):
    status: Literal["received"]
    format: AudioFormat
    content_type: str
    size_bytes: int


class ErrorDetail(BaseModel):
    """Errors carry a stable `code` so the frontend can show a Burmese message."""

    code: Literal["unsupported_type", "content_mismatch", "too_large", "empty"]
    message: str
