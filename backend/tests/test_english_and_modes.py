"""English questions and answers, and Book / Free mode (Burmese stays as before)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api.conversation import TutorLimits
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter
from app.main import app
from app.services.ai_tutor import (
    NOT_IN_TEXTBOOK,
    NOT_IN_TEXTBOOK_EN,
    AITutorService,
    SourceRef,
    citation_sentence_en,
)
from app.services.rag.lexical import BM25Index, tokenize_english
from app.services.speech_to_text import SpeechToTextService
from app.services.text_to_speech import NothingToSayError, TextToSpeechService
from app.services.textbook_ingestion import detect_language
from app.services.tutor_prompts import build_system_prompt
from app.utils.audio import AudioFormat
from app.utils.english_speech import english_segments, prepare_english_for_speech
from tests.audio_fixtures import encode, speechlike
from tests.test_ai_tutor import FakeModel
from tests.test_rag_tutor import P1, FakeRetrieval
from tests.test_session_ws import ORIGIN, PATH, receive_until, start
from tests.test_synthesize_api import FakeSynthesizer
from tests.test_transcribe_api import FakeRecognizer

EN_ANSWER = "DNA is a double helix. Adenine pairs with thymine."


def ask(model, retrieval, question="What is DNA?", **kwargs):
    service = AITutorService(model, Settings(_env_file=None), retrieval)
    return asyncio.run(service.generate_answer(question, 12, "biology", None, **kwargs))


# --- prompts ------------------------------------------------------------------------------


def test_burmese_book_prompt_is_unchanged_by_the_new_options():
    default = build_system_prompt(12, "biology", spoken=True, passages=[P1])
    explicit = build_system_prompt(
        12, "biology", spoken=True, passages=[P1], language="my", mode="book"
    )
    assert default == explicit
    assert "Answer in Burmese" in default
    assert "general-knowledge mode" not in default


def test_english_prompt_answers_in_english():
    prompt = build_system_prompt(12, "biology", language="en", spoken=True)
    assert "Answer in clear, simple English" in prompt
    assert "Answer in Burmese" not in prompt
    assert "I think you are asking about" in prompt  # spoken: restate the question
    assert "You do NOT have access to any textbook" in prompt


def test_free_mode_prompt_never_includes_passages():
    for language in ("my", "en"):
        prompt = build_system_prompt(12, "biology", passages=[P1], language=language, mode="free")
        assert "general-knowledge mode" in prompt
        assert "Textbook passages for this question" not in prompt


def test_free_mode_is_a_general_assistant_not_tied_to_the_subject():
    for language in ("my", "en"):
        prompt = build_system_prompt(12, "biology", language=language, mode="free")
        assert "can ask about anything" in prompt
        assert "Biology" not in prompt
        assert "change the subject" not in prompt
        assert "harmful" in prompt  # still refuses unsafe requests
        book = build_system_prompt(12, "biology", language=language, mode="book")
        assert "studying Biology" in book


# --- tutor --------------------------------------------------------------------------------


def test_english_book_mode_searches_english_books_and_cites_in_english():
    model = FakeModel(reply=f"{EN_ANSWER}\nSOURCES: 1, 2")
    retrieval = FakeRetrieval()
    result = ask(model, retrieval, language="en")
    assert retrieval.languages == ["en"]
    assert result.grounded
    assert result.answer.startswith(EN_ANSWER)
    assert result.answer.endswith("This answer is based on ဇီဝဗေဒ, အခန်း ၂, pages 3 and 4.")


def test_english_answer_without_textbook_match_says_so_in_english():
    model = FakeModel(reply=f"{EN_ANSWER}\nSOURCES: none")
    result = ask(model, FakeRetrieval(), language="en")
    assert not result.grounded
    assert result.answer.endswith(NOT_IN_TEXTBOOK_EN)
    assert NOT_IN_TEXTBOOK not in result.answer


def test_free_mode_skips_the_textbook_and_adds_no_note():
    for language in ("my", "en"):
        retrieval = FakeRetrieval()
        result = ask(FakeModel(reply=EN_ANSWER), retrieval, language=language, mode="free")
        assert retrieval.queries == []  # no search at all
        assert result.answer == EN_ANSWER
        assert not result.grounded


def test_citation_sentence_en_single_page_and_no_page():
    assert (
        citation_sentence_en([SourceRef("Biology", "Chapter 2", 23)])
        == "This answer is based on Biology, Chapter 2, page 23."
    )
    assert citation_sentence_en([SourceRef("Notes", None, None)]) == (
        "This answer is based on Notes."
    )


# --- search and ingestion -----------------------------------------------------------------


def test_english_tokenizer_drops_question_words_and_stems_plurals():
    tokens = tokenize_english("What are the strands of DNA made of?")
    assert "strand" in tokens
    assert "dna" in tokens
    assert "what" not in tokens and "the" not in tokens


def test_english_bm25_finds_the_matching_passage():
    docs = [
        "Adenine always pairs with thymine by two hydrogen bonds.",
        "Wool is an animal fibre sheared from sheep and goats.",
    ]
    scores = BM25Index(docs, language="en").scores("Which base pairs with thymine?")
    assert scores[0] > scores[1]
    assert scores[1] == 0


def test_detect_language():
    assert detect_language("DNA is a double helix made of two strands.") == "en"
    burmese_with_terms = "ဒီအင်န်အေ (DNA) သည် ပိုလီနျူကလီယိုတိုက် (Polynucleotide) ကြိုးနှစ်ချောင်း ဖြစ်သည်။"
    assert detect_language(burmese_with_terms) == "my"


# --- English speech text ------------------------------------------------------------------


def test_english_segments_split_long_answers_at_sentences():
    text = "This sentence is long enough to be spoken on its own by the voice. " * 6 + "Done?"
    segments = english_segments(text)
    assert len(segments) > 1
    assert all(len(s) <= 220 for s in segments)
    assert segments[-1].endswith("Done?")


def test_prepare_english_removes_markdown_and_says_symbols():
    assert prepare_english_for_speech("**Water** = H2O") == "Water equals H2O"


class EnglishSynth(FakeSynthesizer):
    language = "en"


def test_english_voice_accepts_english_and_rejects_symbols_only():
    tts = TextToSpeechService(EnglishSynth(seconds=0.1), Settings(_env_file=None))
    assert tts.language == "en"
    assert tts.synthesize("Hello there.").duration_seconds > 0
    with pytest.raises(NothingToSayError):
        tts.synthesize("!!!")


# --- learning session ---------------------------------------------------------------------


class EnglishRecognizer(FakeRecognizer):
    language = "en"


@pytest.fixture
def client():
    settings = Settings(_env_file=None)
    my_synth, en_synth = FakeSynthesizer(seconds=0.1), EnglishSynth(seconds=0.1)
    model = FakeModel(reply=EN_ANSWER)
    app.state.stt = SpeechToTextService(FakeRecognizer(), settings)
    app.state.stt_en = SpeechToTextService(EnglishRecognizer(["What is DNA?"]), settings)
    app.state.tts = TextToSpeechService(my_synth, settings)
    app.state.tts_en = TextToSpeechService(en_synth, settings)
    app.state.tutor = AITutorService(model, settings)
    app.state.tutor_limits = TutorLimits(
        per_client=SlidingWindowLimiter(0, 60), overall=SlidingWindowLimiter(0, 60)
    )
    yield TestClient(app), model, my_synth, en_synth
    app.state.stt = app.state.stt_en = app.state.tts = app.state.tts_en = None
    app.state.tutor = None
    app.state.tutor_limits = TutorLimits.from_settings(Settings(_env_file=None))


def test_ready_reports_english_services_and_defaults(client):
    test_client, *_ = client
    with test_client.websocket_connect(PATH, headers=ORIGIN) as ws:
        ready = start(ws)
    assert ready["asr_en"] is True and ready["tts_en"] is True
    assert ready["language"] == "my" and ready["mode"] == "book"


def test_english_voice_question_uses_whisper_and_the_english_voice(client):
    test_client, model, my_synth, en_synth = client
    recording = encode(speechlike(1.2), 16_000, AudioFormat.WEBM)
    with test_client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws, language="en", mode="free")
        ws.send_json({"type": "ask_audio", "mime": "audio/webm"})
        ws.send_bytes(recording)
        messages = receive_until(ws, "done")

    transcript = next(m for m in messages if m["type"] == "transcript")
    assert transcript["text"] == "What is DNA?"
    answer = next(m for m in messages if m["type"] == "answer")
    assert answer["language"] == "en" and answer["mode"] == "free"
    assert en_synth.texts and not my_synth.texts
    assert "Answer in clear, simple English" in model.calls[0][0].content


def test_switching_language_mid_session(client):
    test_client, model, my_synth, en_synth = client
    with test_client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "set_language", "language": "en"})
        assert ws.receive_json() == {"type": "language", "language": "en"}
        ws.send_json({"type": "set_mode", "mode": "free"})
        assert ws.receive_json() == {"type": "mode", "mode": "free"}
        ws.send_json({"type": "ask_text", "question": "What is DNA?"})
        receive_until(ws, "done")
    assert en_synth.texts and not my_synth.texts


def test_english_voice_question_without_whisper_gives_a_clear_error(client):
    test_client, *_ = client
    app.state.stt_en = None
    recording = encode(speechlike(1.2), 16_000, AudioFormat.WEBM)
    with test_client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws, language="en")
        ws.send_json({"type": "ask_audio", "mime": "audio/webm"})
        ws.send_bytes(recording)
        messages = receive_until(ws, "done")
    assert messages[-1]["type"] == "error"
    assert messages[-1]["code"] == "asr_unavailable"


def test_bad_language_is_rejected(client):
    test_client, *_ = client
    with test_client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "set_language", "language": "fr"})
        assert ws.receive_json()["code"] == "bad_message"
