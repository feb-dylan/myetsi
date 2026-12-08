"""Schemas for Braille translation and BRF export."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.curriculum import Language

BrailleFormat = Literal["brf", "unicode"]
BookBrailleSource = Literal["text", "summary"]


class BrailleTranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=50_000)
    language: Language = "my"
    contracted: bool = False
    width: int = Field(default=40, ge=20, le=60)


class BrailleTranslateResponse(BaseModel):
    unicode: str
    brf: str
    language: Language
    contracted: bool
    pages: int


class BookBrailleResponse(BaseModel):
    book_id: uuid.UUID
    title: str
    language: Language
    source: BookBrailleSource
    contracted: bool
    unicode: str
    brf: str
    pages: int
