"""POST /api/speech/transcribe with a fake engine (fast, no model needed)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.services.asr.base import SpeechRecognizer
from app.services.speech_to_text import SpeechToTextService
from app.utils.audio import AudioFormat
from tests.audio_fixtures import encode, silence, speechlike

URL = "/api/speech/transcribe"


class FakeRecognizer(SpeechRecognizer):
    name = "fake"

    def __init__(self, tokens: list[str] | None = None, error: Exception | None = None):
        self.tokens = tokens if tokens is not None else ["ဓာတ်", "ပုံ"]
        self.error = error
        self.calls: list[np.ndarray] = []

    def recognize(self, samples: np.ndarray) -> list[str]:
        self.calls.append(samples)
        if self.error:
            raise self.error
        return self.tokens


@pytest.fixture
def make_client():
    def _make(recognizer: SpeechRecognizer | None = None, settings: Settings | None = None):
        app.state.stt = (
            SpeechToTextService(recognizer, settings or Settings()) if recognizer else None
        )
        return TestClient(app)

    yield _make
    app.state.stt = None


def post(client: TestClient, body: bytes, content_type: str = "audio/webm;codecs=opus"):
    return client.post(URL, content=body, headers={"Content-Type": content_type})


@pytest.mark.parametrize(
    ("fmt", "content_type"),
    [
        (AudioFormat.WEBM, "audio/webm;codecs=opus"),
        (AudioFormat.OGG, "audio/ogg;codecs=opus"),
        (AudioFormat.MP4, "audio/mp4"),
        (AudioFormat.WAV, "audio/wav"),
    ],
)
def test_transcribes_every_browser_format(make_client, fmt, content_type):
    recognizer = FakeRecognizer()
    client = make_client(recognizer)
    response = post(client, encode(speechlike(1.5), 16_000, fmt), content_type)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["text"] == "ဓာတ်ပုံ"
    assert body["syllables"] == ["ဓာတ်", "ပုံ"]
    assert body["language"] == "my"
    assert body["status"] == "completed"
    assert body["engine"] == "fake"
    assert body["duration_seconds"] == pytest.approx(1.5, abs=0.15)
    # The engine received 16 kHz mono float32 samples.
    samples = recognizer.calls[0]
    assert samples.dtype == np.float32 and samples.ndim == 1


def test_503_when_asr_not_loaded(make_client):
    client = make_client(None)
    response = post(client, encode(speechlike(1.0), 16_000, AudioFormat.WEBM))
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "asr_unavailable"


def test_validation_still_applies(make_client):
    client = make_client(FakeRecognizer())
    assert post(client, b"", "audio/webm").json()["detail"]["code"] == "empty"
    assert post(client, b"hello", "text/plain").json()["detail"]["code"] == "unsupported_type"
    assert post(client, b"OggS....", "audio/webm").json()["detail"]["code"] == "content_mismatch"


@pytest.mark.parametrize(
    ("audio", "code"),
    [
        (silence(2.0), "no_speech"),
        (np.concatenate([silence(1.0), speechlike(0.05), silence(1.0)]), "too_short"),
    ],
)
def test_audio_problems_return_422_with_code(make_client, audio, code):
    client = make_client(FakeRecognizer())
    response = post(client, encode(audio, 16_000, AudioFormat.WEBM))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code


def test_too_long_audio_is_rejected(make_client):
    client = make_client(FakeRecognizer(), Settings(max_audio_seconds=1))
    response = post(client, encode(speechlike(4.0), 16_000, AudioFormat.WAV), "audio/wav")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "too_long"


def test_undecodable_audio_returns_decode_failed(make_client):
    client = make_client(FakeRecognizer())
    response = post(client, b"\x1a\x45\xdf\xa3" + b"\x00" * 300)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "decode_failed"


def test_engine_returning_nothing_is_no_speech(make_client):
    client = make_client(FakeRecognizer(tokens=[]))
    response = post(client, encode(speechlike(1.0), 16_000, AudioFormat.WEBM))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "no_speech"


def test_engine_crash_returns_500_without_leaking_details(make_client):
    client = make_client(FakeRecognizer(error=RuntimeError("secret internal detail")))
    response = post(client, encode(speechlike(1.0), 16_000, AudioFormat.WEBM))
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "transcription_failed"
    assert "secret" not in response.text
