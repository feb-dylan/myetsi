"""OpenAICompatibleModel against a mocked HTTP transport (no network, no API key)."""

import asyncio
import json

import httpx
import pytest

from app.services.llm import (
    ChatMessage,
    LLMRateLimitedError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.services.llm.openai_compatible import OpenAICompatibleModel, clean_reply

MESSAGES = [ChatMessage("system", "Be a tutor."), ChatMessage("user", "ရေ ဆိုတာ ဘာလဲ။")]


def ok_body(content: str | None, finish_reason: str = "stop") -> dict:
    return {
        "model": "test-model",
        "choices": [
            {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 34},
    }


def run(handler, **kwargs):
    model = OpenAICompatibleModel(
        base_url="https://llm.example/v1",
        model="test-model",
        api_key="secret-key",
        transport=httpx.MockTransport(handler),
        **kwargs,
    )

    async def go():
        try:
            return await model.complete(MESSAGES, max_tokens=100, temperature=0.2)
        finally:
            await model.aclose()

    return asyncio.run(go())


def test_sends_openai_request_and_parses_reply():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body("ရေသည် အရည်ဖြစ်သည်။"))

    result = run(handler, extra_body={"top_p": 0.9})

    assert seen["url"] == "https://llm.example/v1/chat/completions"
    assert seen["auth"] == "Bearer secret-key"
    body = seen["body"]
    assert body["model"] == "test-model"
    assert body["messages"][1] == {"role": "user", "content": "ရေ ဆိုတာ ဘာလဲ။"}
    assert body["max_tokens"] == 100
    assert body["temperature"] == 0.2
    assert body["stream"] is False
    assert body["top_p"] == 0.9
    assert result.text == "ရေသည် အရည်ဖြစ်သည်။"
    assert result.finish_reason == "stop"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 34


def test_no_auth_header_without_key():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        return httpx.Response(200, json=ok_body("ok"))

    model = OpenAICompatibleModel(
        base_url="http://localhost:11434/v1", model="m", transport=httpx.MockTransport(handler)
    )

    async def go():
        try:
            return await model.complete(MESSAGES, max_tokens=10, temperature=0)
        finally:
            await model.aclose()

    assert asyncio.run(go()).text == "ok"


def test_strips_reasoning_block():
    result = run(lambda r: httpx.Response(200, json=ok_body("<think>hidden</think>\nအဖြေ")))
    assert result.text == "အဖြေ"


def test_rate_limit_carries_retry_after():
    with pytest.raises(LLMRateLimitedError) as info:
        run(lambda r: httpx.Response(429, headers={"retry-after": "30"}))
    assert info.value.retry_after_seconds == 30.0
    assert info.value.code == "llm_rate_limited"


@pytest.mark.parametrize("status", [401, 403, 500, 503])
def test_http_errors_are_unavailable(status):
    with pytest.raises(LLMUnavailableError):
        run(lambda r: httpx.Response(status, json={"error": "nope"}))


def test_timeout():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMTimeoutError):
        run(handler)


def test_connection_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(LLMUnavailableError):
        run(handler)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json=ok_body(None)),
        httpx.Response(200, json=ok_body("   ")),
        httpx.Response(200, json=ok_body("<think>never finished")),
    ],
)
def test_unusable_responses(response):
    with pytest.raises(LLMResponseError):
        run(lambda r: response)


def test_clean_reply_normalizes_to_nfc():
    decomposed = "é"
    assert clean_reply(decomposed) == "é"


def test_errors_do_not_leak_content(caplog):
    caplog.set_level("DEBUG")
    with pytest.raises(LLMUnavailableError):
        run(lambda r: httpx.Response(500))
    assert "ရေ" not in caplog.text
    assert "secret-key" not in caplog.text
