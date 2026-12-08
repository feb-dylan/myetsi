"""Voice command request and response schemas."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.voice_commands import CommandAction


class VoiceCommandMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=300)


class VoiceCommandResponse(BaseModel):
    recognized: bool
    transcript: str
    action: CommandAction | None = None
    target: str | None = None
    confidence: float = 0.0
    language: Literal["my", "en"] = "my"
