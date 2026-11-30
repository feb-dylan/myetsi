"""WebSocket /ws/learning-session with fake ASR, tutor and TTS engines."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.conversation import TutorLimits
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter
from app.main import app
from app.services.ai_tutor import AITutorService
from app.services.llm.base import LLMTimeoutError
from app.services.speech_to_text import SpeechToTextService
from app.services.text_to_speech import TextToSpeechService
from app.utils.audio import AudioFormat
from tests.audio_fixtures import encode, speechlike
from tests.test_ai_tutor import FakeModel
from tests.test_synthesize_api import FakeSynthesizer, read_wav
from tests.test_transcribe_api import FakeRecognizer

PATH = "/ws/learning-session"
ORIGIN = {"origin": "http://localhost:5173"}
ANSWER = "ပထမ စာကြောင်း ဖြစ်ပါတယ်။ ဒုတိယ စာကြောင်း ဖြစ်ပါတယ်။"


@pytest.fixture
def setup():
    def _setup(
        *,
        stt=True,
        tutor_model=None,
        tts: FakeSynthesizer | None | bool = True,
        per_client=0,
    ):
        settings = Settings(_env_file=None)
        app.state.stt = SpeechToTextService(FakeRecognizer(), settings) if stt else None
        model = tutor_model if tutor_model is not None else FakeModel(reply=ANSWER)
        app.state.tutor = AITutorService(model, settings) if model else None
        synth = FakeSynthesizer(seconds=0.2) if tts is True else tts
        app.state.tts = TextToSpeechService(synth, settings) if synth else None
        app.state.tutor_limits = TutorLimits(
            per_client=SlidingWindowLimiter(per_client, 60),
            overall=SlidingWindowLimiter(0, 60),
        )
        return TestClient(app), model

    yield _setup
    app.state.stt = app.state.tutor = app.state.tts = None
    app.state.tutor_limits = TutorLimits.from_settings(Settings(_env_file=None))


def start(ws, **extra):
    ws.send_json({"type": "start", "grade": 12, "subject": "biology", **extra})
    ready = ws.receive_json()
    assert ready["type"] == "ready"
    return ready


def receive_until(ws, msg_type: str) -> list[dict]:
    """Collect JSON messages (and audio payloads) until one of `msg_type` arrives."""
    messages: list[dict] = []
    while True:
        message = ws.receive_json()
        if message["type"] == "audio":
            message["_wav"] = ws.receive_bytes()
        messages.append(message)
        if message["type"] == msg_type or message["type"] == "error":
            return messages


def test_ready_reports_available_services(setup):
    client, _ = setup(stt=False, tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        ready = start(ws)
    assert ready["asr"] is False
    assert ready["tts"] is False
    assert ready["tutor"] is True
    assert ready["session_id"]


def test_text_question_full_turn_with_audio_segments(setup):
    client, model = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ရေ ဆိုတာ ဘာလဲ။"})
        messages = receive_until(ws, "done")

    types = [m["type"] for m in messages]
    assert types == ["status", "answer", "status", "audio", "audio", "done"]
    assert messages[0]["stage"] == "thinking"
    answer = messages[1]
    assert answer["answer"] == ANSWER
    assert answer["segments"] == 2
    assert answer["grounded"] is False
    assert messages[2]["stage"] == "speaking"
    audio = [m for m in messages if m["type"] == "audio"]
    assert [a["index"] for a in audio] == [0, 1]
    assert all(a["total"] == 2 for a in audio)
    rate, _ = read_wav(audio[0]["_wav"])
    assert rate == 22_050
    assert len({m["turn"] for m in messages}) == 1
    assert model.calls[0][-1].content == "ရေ ဆိုတာ ဘာလဲ။"


def test_audio_question_is_transcribed_first(setup):
    client, model = setup()
    recording = encode(speechlike(1.2), 16_000, AudioFormat.WEBM)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_audio", "mime": "audio/webm;codecs=opus"})
        ws.send_bytes(recording)
        messages = receive_until(ws, "done")

    assert messages[0] == {"type": "status", "turn": 1, "stage": "transcribing"}
    assert messages[1] == {"type": "transcript", "turn": 1, "text": "ဓာတ်ပုံ"}
    assert messages[2]["stage"] == "thinking"
    assert model.calls[0][-1].content == "ဓာတ်ပုံ"


def test_done_reports_stage_timings(setup, caplog):
    """Phase 8.4: every turn reports how long each stage took (numbers only)."""
    client, _ = setup()
    recording = encode(speechlike(1.2), 16_000, AudioFormat.WEBM)
    with caplog.at_level("INFO", logger="app.api.session"):
        with client.websocket_connect(PATH, headers=ORIGIN) as ws:
            start(ws)
            ws.send_json({"type": "ask_audio", "mime": "audio/webm;codecs=opus"})
            ws.send_bytes(recording)
            voice = receive_until(ws, "done")[-1]["timings"]
            ws.send_json({"type": "ask_text", "question": "ရေ ဆိုတာ ဘာလဲ။"})
            typed = receive_until(ws, "done")[-1]["timings"]

    assert voice["audio_bytes"] == len(recording)
    for key in ("asr_ms", "tutor_ms", "answer_ms", "tts_ms", "first_audio_ms", "total_ms"):
        assert voice[key] >= 0, key
    assert voice["answer_ms"] <= voice["first_audio_ms"] <= voice["total_ms"]
    assert voice["audio_seconds"] == pytest.approx(0.4, abs=0.05)  # 2 segments x 0.2 s
    assert "asr_ms" not in typed and "audio_bytes" not in typed
    logged = [r.getMessage() for r in caplog.records if "timings" in r.getMessage()]
    assert len(logged) == 2 and "total_ms=" in logged[0]
    assert "ရေ" not in " ".join(logged)  # the question is never logged


def test_follow_up_uses_session_history(setup):
    client, model = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ပထမ"})
        receive_until(ws, "done")
        ws.send_json({"type": "ask_text", "question": "ဒုတိယ"})
        messages = receive_until(ws, "done")

    assert messages[0]["turn"] == 2
    roles = [m.role for m in model.calls[1]]
    assert roles == ["system", "user", "assistant", "user"]
    assert model.calls[1][1].content == "ပထမ"


def test_history_from_start_restores_a_conversation(setup):
    client, model = setup(tts=None)
    history = [
        {"role": "user", "content": "ဗို့အား ဆိုတာ ဘာလဲ။"},
        {"role": "assistant", "content": "ဗို့အား ဆိုတာ ..."},
    ]
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws, history=history)
        ws.send_json({"type": "ask_text", "question": "ဆက်ပြောပါ"})
        receive_until(ws, "done")
    assert [m.role for m in model.calls[0]] == ["system", "user", "assistant", "user"]


def test_reset_forgets_history(setup):
    client, model = setup(tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ပထမ"})
        receive_until(ws, "done")
        ws.send_json({"type": "reset"})
        assert ws.receive_json() == {"type": "reset"}
        ws.send_json({"type": "ask_text", "question": "ဒုတိယ"})
        receive_until(ws, "done")
    assert [m.role for m in model.calls[1]] == ["system", "user"]


def test_set_subject(setup):
    client, model = setup(tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "set_subject", "subject": "physics"})
        assert ws.receive_json() == {"type": "subject", "subject": "physics"}
        ws.send_json({"type": "ask_text", "question": "မေး"})
        receive_until(ws, "done")
    assert "Physics" in model.calls[0][0].content


def test_without_tts_the_answer_is_text_only(setup):
    client, _ = setup(tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "မေး"})
        messages = receive_until(ws, "done")
    assert [m["type"] for m in messages] == ["status", "answer", "done"]
    assert messages[1]["segments"] == 0


def test_tts_failure_keeps_the_text_answer(setup):
    client, _ = setup(tts=FakeSynthesizer(error=RuntimeError("boom")))
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "မေး"})
        messages = receive_until(ws, "done")
    types = [m["type"] for m in messages]
    assert "answer" in types
    assert {"type": "audio_error", "turn": 1, "index": 0, "code": "synthesis_failed"} in messages
    assert types[-1] == "done"


def test_tutor_error_is_reported_with_stage(setup):
    client, _ = setup(tutor_model=FakeModel(error=LLMTimeoutError("slow")))
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "မေး"})
        messages = receive_until(ws, "done")
    assert messages[-1] == {"type": "error", "turn": 1, "code": "llm_timeout", "stage": "thinking"}


def test_asr_unavailable(setup):
    client, _ = setup(stt=False)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_audio", "mime": "audio/webm"})
        ws.send_bytes(encode(speechlike(1.0), 16_000, AudioFormat.WEBM))
        messages = receive_until(ws, "done")
    assert messages[-1]["code"] == "asr_unavailable"
    assert messages[-1]["stage"] == "transcribing"


@pytest.mark.parametrize(
    ("mime", "payload", "code"),
    [
        ("audio/flac", None, "unsupported_type"),
        ("audio/webm", b"not audio at all", "content_mismatch"),
        ("audio/webm", b"", "empty"),
    ],
)
def test_bad_audio(setup, mime, payload, code):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_audio", "mime": mime})
        if payload is not None:
            ws.send_bytes(payload)
        assert ws.receive_json()["code"] == code


def test_binary_without_ask_audio_is_rejected(setup):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_bytes(b"\x1a\x45\xdf\xa3")
        assert ws.receive_json()["code"] == "bad_message"


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        json.dumps({"type": "unknown"}),
        json.dumps({"type": "ask_text"}),
        json.dumps({"type": "ask_text", "question": "x" * 5000}),
    ],
)
def test_bad_messages_are_rejected_without_echo(setup, raw):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_text(raw)
        error = ws.receive_json()
    assert error["code"] == "bad_message"
    assert "x" * 50 not in json.dumps(error)


def test_must_start_first(setup):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        ws.send_json({"type": "ask_text", "question": "မေး"})
        assert ws.receive_json()["code"] == "session_not_started"


def test_start_rejects_unsupported_grade(setup):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        ws.send_json({"type": "start", "grade": 9, "subject": "biology"})
        assert ws.receive_json()["code"] == "unsupported_grade"


def test_ping(setup):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_rate_limit(setup):
    client, _ = setup(tts=None, per_client=1)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ပထမ"})
        receive_until(ws, "done")
        ws.send_json({"type": "ask_text", "question": "ဒုတိယ"})
        error = ws.receive_json()
    assert error["code"] == "rate_limited"
    assert error["retry_after"] >= 1


def test_other_origins_are_refused(setup):
    client, _ = setup()
    with pytest.raises(WebSocketDisconnect) as info:
        with client.websocket_connect(PATH, headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()
    assert info.value.code == 1008


def test_same_address_origin_is_allowed(setup):
    # Phase 9: the site is served by this server under a tunnel address that changes on
    # every start, so an Origin equal to the request's Host is accepted.
    client, _ = setup()
    with client.websocket_connect(PATH, headers={"origin": "https://testserver"}) as ws:
        assert start(ws)["type"] == "ready"


class SlowModel(FakeModel):
    """Blocks until released, so a turn can be interrupted mid-way."""

    def __init__(self):
        super().__init__(reply=ANSWER)
        self.release = asyncio.Event()

    async def complete(self, messages, *, max_tokens, temperature):
        self.calls.append(messages)
        if len(self.calls) == 1:
            await self.release.wait()
        return await super().complete(messages, max_tokens=max_tokens, temperature=temperature)


def test_new_question_interrupts_the_running_turn(setup):
    model = SlowModel()
    client, _ = setup(tutor_model=model, tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ပထမ"})
        assert ws.receive_json()["stage"] == "thinking"
        ws.send_json({"type": "ask_text", "question": "ဒုတိယ"})
        assert ws.receive_json() == {"type": "cancelled", "turn": 1}
        messages = receive_until(ws, "done")
    assert all(m["turn"] == 2 for m in messages)
    # The cancelled question never entered the history.
    assert [m.role for m in model.calls[1]] == ["system", "user"]


def test_cancel(setup):
    model = SlowModel()
    client, _ = setup(tutor_model=model, tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ပထမ"})
        ws.receive_json()
        ws.send_json({"type": "cancel"})
        assert ws.receive_json() == {"type": "cancelled", "turn": 1}
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_nothing_is_logged(setup, caplog):
    caplog.set_level("DEBUG")
    client, _ = setup(tutor_model=FakeModel(reply="လျှို့ဝှက် အဖြေ ဖြစ်ပါတယ်။"))
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ကိုယ်ရေး မေးခွန်း"})
        receive_until(ws, "done")
    assert "ကိုယ်ရေး" not in caplog.text
    assert "လျှို့ဝှက်" not in caplog.text


def test_client_chosen_turn_numbers_are_echoed(setup):
    client, _ = setup(tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "မေး", "turn": 7})
        messages = receive_until(ws, "done")
    assert {m["turn"] for m in messages} == {7}


def test_rejected_audio_error_carries_the_turn(setup):
    client, _ = setup()
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_audio", "mime": "audio/webm", "turn": 3})
        ws.send_bytes(b"not audio")
        assert ws.receive_json() == {"type": "error", "turn": 3, "code": "content_mismatch"}
        ws.send_json({"type": "ask_text", "question": "မေး", "turn": 4})
        assert {m["turn"] for m in receive_until(ws, "done")} == {4}


def test_speak_false_skips_synthesis(setup):
    synth = FakeSynthesizer(seconds=0.1)
    client, _ = setup(tts=synth)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws, speak=False)
        ws.send_json({"type": "ask_text", "question": "မေး"})
        messages = receive_until(ws, "done")
        assert [m["type"] for m in messages] == ["status", "answer", "done"]
        ws.send_json({"type": "set_speak", "speak": True})
        assert ws.receive_json() == {"type": "speak", "speak": True}
        ws.send_json({"type": "ask_text", "question": "မေး"})
        assert "audio" in [m["type"] for m in receive_until(ws, "done")]
    assert len(synth.texts) == 2


def test_voice_questions_tell_the_tutor_about_recognition_errors(setup):
    client, model = setup(tts=None)
    with client.websocket_connect(PATH, headers=ORIGIN) as ws:
        start(ws)
        ws.send_json({"type": "ask_text", "question": "ရိုက်ထားတာ", "turn": 1})
        receive_until(ws, "done")
        ws.send_json({"type": "ask_audio", "mime": "audio/webm", "turn": 2})
        ws.send_bytes(encode(speechlike(1.2), 16_000, AudioFormat.WEBM))
        receive_until(ws, "done")
    assert "speech recognizer" not in model.calls[0][0].content  # typed
    assert "speech recognizer" in model.calls[1][0].content  # spoken
