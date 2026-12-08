"""Voice command matching and endpoint tests."""

from dataclasses import dataclass
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.voice_commands import match_voice_command


@pytest.mark.parametrize(
    ("phrase", "action", "target"),
    [
        ("ဇီဝဗေဒ", "subject", "biology"),
        ("ရူပဗေဒ သို့ သွားပါ", "subject", "physics"),
        ("biology", "subject", "biology"),
        ("အနှစ်ချုပ်", "study_action", "summarize"),
        ("summarize", "study_action", "summarize"),
        ("စာမေးပွဲ", "study_action", "quiz"),
        ("start quiz", "study_action", "quiz"),
        ("အထွေထွေ ဗဟုသုတ", "mode", "free"),
        ("book mode", "mode", "book"),
        ("အင်္ဂလိပ်လို", "language", "en"),
        ("မြန်မာလို", "language", "my"),
        ("ခဏရပ်", "playback", "pause"),
        ("resume", "playback", "resume"),
        ("ဆက်ဖွင့်", "playback", "resume"),
        ("next question", "playback", "next"),
        ("restart quiz", "playback", "restart"),
        ("exit quiz", "playback", "exit"),
        ("read again", "playback", "read_again"),
        ("ထပ်ဖတ်ပါ", "playback", "read_again"),
        ("save settings", "playback", "save_settings"),
        ("ပြန်ဖွင့်", "playback", "replay"),
        ("stop", "playback", "stop"),
        ("စကားဝိုင်းအသစ်", "playback", "new_conversation"),
        ("braille", "playback", "braille"),
        ("log out", "playback", "logout"),
        ("take a photo", "playback", "photo_page"),
        ("ဓာတ်ပုံ", "playback", "photo_page"),
        ("မျက်မမြင်စာ", "playback", "braille"),
        ("မှတ်တမ်း", "navigate", "/history"),
        ("ဆက်တင်", "navigate", "/settings"),
        ("ပင်မစာမျက်နှာ", "navigate", "/"),
        ("help", "playback", "help"),
    ],
)
def test_match_voice_command(phrase, action, target):
    cmd = match_voice_command(phrase)
    assert cmd is not None
    assert cmd.action == action
    assert cmd.target == target


def test_unknown_voice_command_returns_none():
    assert match_voice_command("မနေ့က မိုးရွာခဲ့ပါတယ်") is None
    assert match_voice_command("   ") is None


def test_questions_containing_command_words_do_not_fire():
    # Ordinary questions that merely contain a command phrase must not be hijacked.
    assert match_voice_command("အိမ်မှာ နေ့တိုင်းလေ့လာတယ်") is None
    assert match_voice_command("အသစ်ထပ်မေးချင်တယ်") is None
    assert match_voice_command("စာမေးပွဲမှာ ဘယ်လိုဖြေရမလဲ") is None
    assert match_voice_command("tell me about the history of biology") is None
    assert match_voice_command("what is photosynthesis") is None


def test_voice_command_match_and_audio_endpoints():
    app = create_app()
    with TestClient(app) as client:
        r = client.post("/api/voice/command/match", json={"text": "စာမေးပွဲ"})
        assert r.status_code == 200
        assert r.json()["recognized"] is True
        assert r.json()["action"] == "study_action"
        assert r.json()["target"] == "quiz"

        r_miss = client.post("/api/voice/command/match", json={"text": "random unrelated text"})
        assert r_miss.status_code == 200
        assert r_miss.json()["recognized"] is False

        @dataclass
        class FakeSttResult:
            text: str
            syllables: list[str]
            language: str
            duration_seconds: float
            processing_ms: int
            engine: str

        class FakeStt:
            def transcribe(self, data, fmt):
                return FakeSttResult("ဇီဝဗေဒ", ["ဇီ", "ဝ", "ဗေ", "ဒ"], "my", 1.2, 50, "fake")

        app.state.stt = FakeStt()
        with patch("app.api.speech.sniff_format", return_value="wav"):
            r_audio = client.post(
                "/api/voice/command",
                content=b"RIFF\x00\x00\x00\x00WAVEfmt ",
                headers={"Content-Type": "audio/wav"},
            )
        assert r_audio.status_code == 200
        body = r_audio.json()
        assert body["recognized"] is True
        assert body["action"] == "subject"
        assert body["target"] == "biology"


@dataclass
class _FakeResult:
    text: str
    syllables: list[str]
    language: str
    duration_seconds: float
    processing_ms: int
    engine: str


class _RecordingStt:
    def __init__(self, name: str):
        self.name = name
        self.calls = 0

    def transcribe(self, data, fmt):
        self.calls += 1
        return _FakeResult("stop", [], self.name, 1.0, 10, self.name)


def test_voice_command_audio_english_uses_english_stt():
    app = create_app()
    my_stt, en_stt = _RecordingStt("my"), _RecordingStt("en")
    with (
        TestClient(app) as client,
        patch("app.api.speech.sniff_format", return_value="wav"),
    ):
        app.state.stt, app.state.stt_en = my_stt, en_stt
        r = client.post(
            "/api/voice/command?language=en",
            content=b"RIFF\x00\x00\x00\x00WAVEfmt ",
            headers={"Content-Type": "audio/wav"},
        )
    assert r.status_code == 200
    assert en_stt.calls == 1
    assert my_stt.calls == 0


def test_voice_command_audio_rate_limited(monkeypatch):
    import app.api.voice as voice_api
    from app.core.rate_limit import SlidingWindowLimiter

    monkeypatch.setattr(voice_api, "_voice_limiter", SlidingWindowLimiter(2, 60))
    app = create_app()
    payload = dict(content=b"RIFF\x00\x00\x00\x00WAVEfmt ", headers={"Content-Type": "audio/wav"})
    with (
        TestClient(app) as client,
        patch("app.api.speech.sniff_format", return_value="wav"),
    ):
        app.state.stt = _RecordingStt("my")
        assert client.post("/api/voice/command", **payload).status_code == 200
        assert client.post("/api/voice/command", **payload).status_code == 200
        limited = client.post("/api/voice/command", **payload)
    assert limited.status_code == 429
    assert limited.json()["detail"]["code"] == "rate_limited"
