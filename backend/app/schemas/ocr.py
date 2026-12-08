"""OCR endpoint schemas."""

from typing import Literal

from pydantic import BaseModel


class OcrResponse(BaseModel):
    text: str
    language: Literal["my", "en"]
    processing_ms: int
    engine: str = "tesseract"
