"""Client for any OpenAI-compatible chat completions API.

One adapter covers every candidate we evaluate: SEA-LION (api.sea-lion.ai/v1), OpenRouter,
Groq, Hugging Face routers and a local Ollama server (localhost:11434/v1). Called directly
with httpx instead of a vendor SDK, so no provider is hard-wired.

Privacy: prompts and answers are student data. They are never logged here; only timing,
status codes and the model name are.
"""

import logging
import re
import time
import unicodedata

import httpx

from app.services.llm.base import (
    ChatMessage,
    Completion,
    LanguageModel,
    LLMRateLimitedError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

# Reasoning models (Qwen3, DeepSeek-R1, ...) may prepend their hidden reasoning.
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_UNCLOSED_THINK = re.compile(r"^\s*<think>.*", re.DOTALL | re.IGNORECASE)


def clean_reply(text: str) -> str:
    """Remove reasoning blocks and normalize to NFC Myanmar Unicode."""
    text = _THINK_BLOCK.sub("", text)
    # A reply cut off mid-reasoning has no usable answer at all.
    text = _UNCLOSED_THINK.sub("", text)
    return unicodedata.normalize("NFC", text).strip()


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


class OpenAICompatibleModel(LanguageModel):
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 60.0,
        extra_body: dict[str, object] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.model = model
        self.name = model
        self._extra_body = extra_body or {}
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            headers=headers,
            timeout=httpx.Timeout(timeout_seconds, connect=10.0),
            transport=transport,
        )

    async def complete(
        self,
        messages: list[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> Completion:
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
            **self._extra_body,
        }
        started = time.perf_counter()
        try:
            response = await self._client.post("chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("The language model did not answer in time.") from exc
        except httpx.HTTPError as exc:
            logger.warning("LLM request failed (%s): %s", self.name, type(exc).__name__)
            raise LLMUnavailableError("Could not reach the language model.") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        status = response.status_code
        if status == 429:
            raise LLMRateLimitedError(
                "The language model is busy (rate limit).", _retry_after(response)
            )
        if status in (401, 403):
            logger.error("LLM rejected credentials (%s): HTTP %d", self.name, status)
            raise LLMUnavailableError("The language model rejected our credentials.")
        if status >= 400:
            logger.warning("LLM error (%s): HTTP %d", self.name, status)
            raise LLMUnavailableError(f"The language model returned HTTP {status}.")

        try:
            body = response.json()
            choice = body["choices"][0]
            raw = choice["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMResponseError("The language model returned an unexpected response.") from exc

        text = clean_reply(raw)
        if not text:
            raise LLMResponseError("The language model returned an empty answer.")

        usage = body.get("usage") or {}
        logger.info("LLM answered in %d ms (%s)", latency_ms, self.name)
        return Completion(
            text=text,
            model=str(body.get("model") or self.model),
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason"),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
