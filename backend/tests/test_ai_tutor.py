"""AITutorService with a fake language model (no network, no API key)."""

import asyncio

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.services.ai_tutor import (
    AITutorService,
    ConversationTurn,
    TutorInputError,
    build_language_model,
    to_spoken_text,
    trim_to_last_sentence,
)
from app.services.llm.base import (
    ChatMessage,
    Completion,
    LanguageModel,
    LLMRateLimitedError,
    LLMResponseError,
    LLMUnavailableError,
)
from app.services.llm.openai_compatible import OpenAICompatibleModel
from app.services.tutor_prompts import PROMPT_VERSION


class FakeModel(LanguageModel):
    name = "fake-llm"

    def __init__(self, reply="ရေသည် အရည် ဖြစ်ပါတယ်။", finish_reason="stop", error=None):
        self.reply = reply
        self.finish_reason = finish_reason
        self.error = error
        self.calls: list[list[ChatMessage]] = []
        self.kwargs: dict = {}
        self.closed = False

    async def complete(self, messages, *, max_tokens, temperature):
        self.calls.append(messages)
        self.kwargs = {"max_tokens": max_tokens, "temperature": temperature}
        if self.error:
            raise self.error
        return Completion(self.reply, "fake-llm", 42, self.finish_reason)

    async def aclose(self):
        self.closed = True


def ask(model, question="ရေ ဆိုတာ ဘာလဲ။", grade=12, subject="chemistry", history=None, **cfg):
    service = AITutorService(model, Settings(**cfg))
    return asyncio.run(service.generate_answer(question, grade, subject, history))


def test_builds_prompt_and_returns_answer():
    model = FakeModel()
    result = ask(model)

    messages = model.calls[0]
    assert messages[0].role == "system"
    assert "Chemistry" in messages[0].content and "Grade 12" in messages[0].content
    assert messages[-1] == ChatMessage("user", "ရေ ဆိုတာ ဘာလဲ။")
    assert model.kwargs == {"max_tokens": 800, "temperature": 0.3}
    assert result.answer == "ရေသည် အရည် ဖြစ်ပါတယ်။"
    assert result.model == "fake-llm"
    assert result.latency_ms == 42
    assert result.truncated is False
    assert result.grounded is False
    assert result.prompt_version == PROMPT_VERSION


def test_history_is_passed_in_order():
    model = FakeModel()
    history = [
        ConversationTurn("user", "ဗို့အား ဆိုတာ ဘာလဲ။"),
        ConversationTurn("assistant", "ဗို့အား ဆိုတာ ..."),
    ]
    ask(model, question="လျှပ်စီးကြောင်းနဲ့ ဘယ်လို ဆက်စပ်လဲ။", subject="physics", history=history)
    roles = [m.role for m in model.calls[0]]
    assert roles == ["system", "user", "assistant", "user"]
    assert model.calls[0][1].content == "ဗို့အား ဆိုတာ ဘာလဲ။"


def test_history_keeps_only_most_recent_messages():
    model = FakeModel()
    history = [
        ConversationTurn("user" if i % 2 == 0 else "assistant", f"turn {i}") for i in range(20)
    ]
    ask(model, history=history, tutor_max_history_messages=4)
    kept = [m.content for m in model.calls[0][1:-1]]
    assert kept == ["turn 16", "turn 17", "turn 18", "turn 19"]


def test_history_char_budget_drops_oldest_and_starts_with_user():
    model = FakeModel()
    history = [
        ConversationTurn("user", "a" * 50),
        ConversationTurn("assistant", "b" * 50),
        ConversationTurn("user", "c" * 50),
        ConversationTurn("assistant", "d" * 50),
    ]
    # Budget fits the last three, but the oldest kept must be a student turn.
    ask(model, history=history, tutor_max_history_chars=160)
    kept = [m.content[0] for m in model.calls[0][1:-1]]
    assert kept == ["c", "d"]


def test_history_messages_are_capped_and_blank_ones_dropped():
    model = FakeModel()
    history = [
        ConversationTurn("user", "   "),
        ConversationTurn("user", "x" * 5000),
        ConversationTurn("assistant", "ok"),
    ]
    ask(model, history=history, tutor_max_message_chars=100, tutor_max_history_chars=10_000)
    middle = model.calls[0][1:-1]
    assert [len(m.content) for m in middle] == [100, 2]


def test_question_is_normalized():
    model = FakeModel()
    ask(model, question="  é  ")
    assert model.calls[0][-1].content == "é"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"question": "   "}, "empty_question"),
        ({"question": "က" * 1001}, "question_too_long"),
        ({"grade": 9}, "unsupported_grade"),
        ({"subject": "history"}, "unsupported_subject"),
    ],
)
def test_invalid_input(kwargs, code):
    model = FakeModel()
    with pytest.raises(TutorInputError) as info:
        ask(model, **kwargs)
    assert info.value.code == code
    assert model.calls == []  # never reaches the model


def test_truncated_answer_is_cut_at_last_full_sentence():
    model = FakeModel(reply="ပထမ စာကြောင်း။ ဒုတိယ စာကြော", finish_reason="length")
    result = ask(model)
    assert result.truncated is True
    assert result.answer == "ပထမ စာကြောင်း။"


def test_markdown_is_removed_for_listening():
    model = FakeModel(reply="## ခေါင်းစဉ်\n**အရေးကြီး** စကား။\n- ပထမ\n- ဒုတိယ\n1. တတိယ")
    result = ask(model)
    assert result.answer == "ခေါင်းစဉ်\nအရေးကြီး စကား။\nပထမ\nဒုတိယ\nတတိယ"


def test_only_symbols_is_an_error():
    with pytest.raises(LLMResponseError):
        ask(FakeModel(reply="**"))


def test_model_errors_propagate():
    with pytest.raises(LLMRateLimitedError):
        ask(FakeModel(error=LLMRateLimitedError("busy")))


def test_content_is_not_logged(caplog):
    caplog.set_level("DEBUG")
    ask(FakeModel(reply="လျှို့ဝှက် အဖြေ။"), question="ကိုယ်ရေး မေးခွန်း")
    assert "ကိုယ်ရေး" not in caplog.text
    assert "လျှို့ဝှက်" not in caplog.text


def test_aclose_closes_model():
    model = FakeModel()
    asyncio.run(AITutorService(model, Settings()).aclose())
    assert model.closed


# --- helpers ---


def test_to_spoken_text_keeps_math_and_plain_text():
    assert to_spoken_text("၂ x ၃ = ၆ ဖြစ်ပါတယ်။") == "၂ x ၃ = ၆ ဖြစ်ပါတယ်။"
    assert to_spoken_text("a*b") == "a*b"


def test_trim_to_last_sentence_without_full_sentence_keeps_text():
    assert trim_to_last_sentence("မပြီးသေး") == "မပြီးသေး"


# --- factory ---


def test_factory_requires_key_for_remote_api():
    with pytest.raises(LLMUnavailableError):
        build_language_model(Settings(_env_file=None, llm_api_key=None))


def test_factory_allows_local_server_without_key():
    model = build_language_model(
        Settings(_env_file=None, llm_base_url="http://localhost:11434/v1", llm_model="m")
    )
    assert isinstance(model, OpenAICompatibleModel)
    asyncio.run(model.aclose())


def test_factory_with_key():
    model = build_language_model(Settings(_env_file=None, llm_api_key=SecretStr("k")))
    assert model.name == "aisingapore/Qwen-SEA-LION-v4.5-27B-IT"
    asyncio.run(model.aclose())


def test_blank_key_counts_as_unset():
    assert Settings(_env_file=None, llm_api_key="").llm_api_key is None


def test_extra_body_from_env_example_disables_thinking(monkeypatch):
    from pathlib import Path

    monkeypatch.delenv("LLM_EXTRA_BODY", raising=False)
    settings = Settings(_env_file=Path(__file__).parent.parent / ".env.example")
    assert settings.llm_extra_body == {"chat_template_kwargs": {"enable_thinking": False}}
    assert settings.llm_api_key is None


def test_factory_passes_extra_body():
    model = build_language_model(
        Settings(_env_file=None, llm_api_key=SecretStr("k"), llm_extra_body={"top_p": 0.5})
    )
    assert model._extra_body == {"top_p": 0.5}
    asyncio.run(model.aclose())
