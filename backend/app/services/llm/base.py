"""Language model interface. Every LLM backend (SEA-LION, Gemma, Qwen, ...) implements this.

AITutorService depends only on `LanguageModel`, so the model or provider can be swapped
through configuration without touching the tutor, the API or the frontend.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    latency_ms: int
    finish_reason: str | None = None
    """'stop' = finished normally, 'length' = cut off by max_tokens."""
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMError(Exception):
    """Base error. `code` is the stable API error code."""

    code = "llm_failed"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class LLMUnavailableError(LLMError):
    """Not configured, unreachable, bad credentials, or a provider-side failure."""

    code = "llm_unavailable"


class LLMTimeoutError(LLMError):
    code = "llm_timeout"


class LLMRateLimitedError(LLMError):
    """The provider's quota or rate limit was hit."""

    code = "llm_rate_limited"

    def __init__(self, message: str, retry_after_seconds: float | None = None):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class LLMResponseError(LLMError):
    """The provider answered, but with nothing usable (malformed or empty)."""

    code = "llm_bad_response"


class LanguageModel(ABC):
    #: Identifier shown in logs and evaluation reports (never includes secrets).
    name: str = "unknown"

    @abstractmethod
    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> Completion:
        """Return the model's reply. Raises LLMError subclasses only."""

    async def aclose(self) -> None:
        """Release network resources. Default: nothing to release."""
        return None
