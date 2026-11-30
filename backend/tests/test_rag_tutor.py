"""Tutor + textbook passages: prompt, SOURCES parsing, citations, honesty notes."""

import asyncio
import uuid

import pytest

from app.core.config import Settings
from app.services.ai_tutor import (
    NOT_IN_TEXTBOOK,
    AITutorService,
    ConversationTurn,
    SourceRef,
    citation_sentence,
    parse_sources,
)
from app.services.textbook_retrieval import Passage
from app.services.tutor_prompts import build_system_prompt
from tests.test_ai_tutor import FakeModel

P1 = Passage(uuid.uuid4(), uuid.uuid4(), "ဇီဝဗေဒ", "အခန်း ၂", 3, "အလင်းဓာတ်...", 0.9)
P2 = Passage(uuid.uuid4(), uuid.uuid4(), "ဇီဝဗေဒ", "အခန်း ၂", 4, "အောက်ဆီဂျင်...", 0.8)


class FakeRetrieval:
    def __init__(self, passages=(P1, P2), has=True, error=None):
        self.passages = list(passages)
        self.has = has
        self.error = error
        self.queries: list[str] = []
        self.languages: list[str] = []

    def has_textbooks(self, grade, subject, language="my"):
        return self.has

    def retrieve_relevant_content(self, question, grade, subject, top_k=None, language="my"):
        self.queries.append(question)
        self.languages.append(language)
        if self.error:
            raise self.error
        return self.passages


def ask(model, retrieval, question="အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ", history=None):
    service = AITutorService(model, Settings(_env_file=None), retrieval)
    return asyncio.run(service.generate_answer(question, 12, "biology", history))


@pytest.mark.parametrize(
    ("text", "used"),
    [
        ("အဖြေ။\nSOURCES: 1, 2", [0, 1]),
        ("အဖြေ။\nSOURCES: ၂", [1]),
        ("အဖြေ။\nsources: none", []),
        ("အဖြေ။\nSOURCES: 1, 9, 1", [0]),  # out of range and duplicates ignored
        ("အဖြေ။", None),
    ],
)
def test_parse_sources(text, used):
    answer, indexes = parse_sources(text, 2)
    assert answer == "အဖြေ။"
    assert indexes == used


def test_citation_sentence_groups_pages():
    text = citation_sentence([SourceRef("ဇီဝဗေဒ", "အခန်း ၂", 4), SourceRef("ဇီဝဗေဒ", "အခန်း ၂", 3)])
    assert text == "ဤအဖြေသည် ဇီဝဗေဒ၊ အခန်း ၂၊ စာမျက်နှာ ၃ နှင့် ၄ ကို အခြေခံထားပါသည်။"


def test_prompt_with_passages_replaces_no_textbook_rule():
    plain = build_system_prompt(12, "biology")
    rag = build_system_prompt(12, "biology", passages=[P1, P2])
    assert "do NOT have access to any textbook" in plain
    assert "do NOT have access to any textbook" not in rag
    assert "[1] (ဇီဝဗေဒ, အခန်း ၂, page 3)" in rag
    assert "SOURCES:" in rag


def test_grounded_answer_cites_only_used_passages():
    model = FakeModel(reply="အပင်တွေ အစာချက်ပါတယ်။\nSOURCES: 2")
    result = ask(model, FakeRetrieval())
    assert result.grounded is True
    assert result.sources == [SourceRef("ဇီဝဗေဒ", "အခန်း ၂", 4)]
    assert "SOURCES" not in result.answer
    assert result.answer.endswith("စာမျက်နှာ ၄ ကို အခြေခံထားပါသည်။")
    assert "[1]" in model.calls[0][0].content  # passages were in the prompt


def test_unused_passages_mean_not_in_textbook():
    result = ask(FakeModel(reply="ယေဘုယျ အဖြေ။\nSOURCES: none"), FakeRetrieval())
    assert result.grounded is False
    assert result.sources == []
    assert result.answer.endswith(NOT_IN_TEXTBOOK)


def test_missing_sources_line_is_not_grounded():
    result = ask(FakeModel(reply="အဖြေ။"), FakeRetrieval())
    assert result.grounded is False


def test_textbook_exists_but_nothing_found():
    model = FakeModel(reply="အဖြေ။")
    result = ask(model, FakeRetrieval(passages=[]))
    assert result.answer.endswith(NOT_IN_TEXTBOOK)
    assert "do NOT have access to any textbook" in model.calls[0][0].content


def test_no_textbook_for_subject_adds_no_note():
    result = ask(FakeModel(reply="အဖြေ။"), FakeRetrieval(has=False))
    assert result.answer == "အဖြေ။"


def test_retrieval_error_does_not_break_the_answer():
    result = ask(FakeModel(reply="အဖြေ။"), FakeRetrieval(error=RuntimeError("db down")))
    assert result.grounded is False
    assert result.answer.endswith(NOT_IN_TEXTBOOK)


def test_short_follow_up_is_searched_with_the_previous_question():
    retrieval = FakeRetrieval()
    history = [
        ConversationTurn("user", "အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ"),
        ConversationTurn("assistant", "..."),
    ]
    ask(FakeModel(reply="အဖြေ။\nSOURCES: 1"), retrieval, "ဘာကြောင့် အရေးကြီးလဲ", history)
    assert retrieval.queries == ["အလင်းဓာတ်ပေါင်းဖွဲ့ခြင်း ဆိုတာ ဘာလဲ ဘာကြောင့် အရေးကြီးလဲ"]


def test_rag_disabled_skips_retrieval():
    retrieval = FakeRetrieval()
    service = AITutorService(
        FakeModel(reply="အဖြေ။"), Settings(_env_file=None, rag_enabled=False), retrieval
    )
    asyncio.run(service.generate_answer("မေး", 12, "biology"))
    assert retrieval.queries == []
