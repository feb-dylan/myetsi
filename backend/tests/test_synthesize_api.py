"""TextToSpeechService and POST /api/speech/synthesize with a fake engine (no model)."""

import io
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter
from app.main import app
from app.services.text_to_speech import NothingToSayError, TextToSpeechService, encode_wav
from app.services.tts.base import SpeechSynthesizer

URL = "/api/speech/synthesize"


class FakeSynthesizer(SpeechSynthesizer):
    name = "fake-tts"
    sample_rate = 44_100

    def __init__(self, seconds: float = 1.0, peak: float = 2.0, error: Exception | None = None):
        self.seconds = seconds
        self.peak = peak
        self.error = error
        self.texts: list[str] = []

    def synthesize(self, text: str) -> np.ndarray:
        self.texts.append(text)
        if self.error:
            raise self.error
        t = np.arange(int(self.sample_rate * self.seconds)) / self.sample_rate
        return (self.peak * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def read_wav(data: bytes) -> tuple[int, np.ndarray]:
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        frames = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        return w.getframerate(), frames


# --- service ---


def test_service_prepares_text_normalizes_and_resamples():
    synth = FakeSynthesizer(seconds=1.0, peak=2.5)
    service = TextToSpeechService(synth, Settings(_env_file=None))
    result = service.synthesize("ရေ (Water) ဆိုတာ H2O ပါ။")

    assert synth.texts == ["ရေ ဆိုတာ အိတ်ချ် 2 အို ပါ။"]
    assert result.media_type == "audio/wav"
    assert result.sample_rate == 22_050
    rate, frames = read_wav(result.audio)
    assert rate == 22_050
    assert abs(frames.size - 22_050) < 50
    peak = np.abs(frames).max() / 32767
    assert 0.85 < peak <= 0.91  # normalized to 0.9: never clipped
    assert result.duration_seconds == pytest.approx(1.0, abs=0.01)
    assert result.engine == "fake-tts"


def test_service_nothing_to_say():
    service = TextToSpeechService(FakeSynthesizer(), Settings(_env_file=None))
    with pytest.raises(NothingToSayError):
        # English words are transliterated now; punctuation alone has nothing to say.
        service.synthesize("!!!")


def test_service_caches_identical_text():
    synth = FakeSynthesizer()
    service = TextToSpeechService(synth, Settings(_env_file=None))
    first = service.synthesize("မင်္ဂလာပါ။")
    second = service.synthesize("မင်္ဂလာပါ။")
    assert synth.texts == ["မင်္ဂလာပါ။"]  # synthesized once, then replayed from cache
    assert second.audio == first.audio
    assert second.processing_ms == 0
    service.synthesize("ကျေးဇူးတင်ပါသည်။")
    assert len(synth.texts) == 2


def test_engine_returning_silence_is_nothing_to_say():
    class Empty(FakeSynthesizer):
        def synthesize(self, text):
            return np.zeros(0, dtype=np.float32)

    with pytest.raises(NothingToSayError):
        TextToSpeechService(Empty(), Settings(_env_file=None)).synthesize("ရေ")


def test_encode_wav_clips():
    rate, frames = read_wav(encode_wav(np.array([2.0, -2.0, 0.0], dtype=np.float32), 8000))
    assert rate == 8000
    assert list(frames) == [32767, -32767, 0]


# --- API ---


@pytest.fixture
def make_client():
    def _make(synth: SpeechSynthesizer | None = None, limit: int = 0):
        app.state.tts = TextToSpeechService(synth, Settings(_env_file=None)) if synth else None
        app.state.tts_limiter = SlidingWindowLimiter(limit, 60)
        return TestClient(app)

    yield _make
    app.state.tts = None
    app.state.tts_limiter = SlidingWindowLimiter(60, 60)


def test_synthesize_returns_wav(make_client):
    response = make_client(FakeSynthesizer(seconds=0.5)).post(
        URL, json={"text": "မင်္ဂလာပါ။", "language": "my"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert float(response.headers["x-audio-duration"]) == pytest.approx(0.5, abs=0.01)
    assert response.headers["x-tts-engine"] == "fake-tts"
    assert response.headers["cache-control"] == "no-store"
    rate, _ = read_wav(response.content)
    assert rate == 22_050


def test_tts_unavailable(make_client):
    response = make_client(None).post(URL, json={"text": "မင်္ဂလာပါ"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "tts_unavailable"


@pytest.mark.parametrize(
    ("text", "code"),
    [("   ", "empty_text"), ("က" * 601, "text_too_long"), ("!!!", "nothing_to_say")],
)
def test_synthesize_input_errors(make_client, text, code):
    response = make_client(FakeSynthesizer()).post(URL, json={"text": text})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code


def test_wrong_language_is_invalid_request(make_client):
    response = make_client(FakeSynthesizer()).post(URL, json={"text": "ရေ", "language": "fr"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_request"


def test_english_without_english_voice_is_503(make_client):
    response = make_client(FakeSynthesizer()).post(URL, json={"text": "Hi.", "language": "en"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "tts_unavailable"


def test_engine_failure_is_500(make_client):
    response = make_client(FakeSynthesizer(error=RuntimeError("boom"))).post(
        URL, json={"text": "ရေ"}
    )
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "synthesis_failed"


def test_rate_limit(make_client):
    client = make_client(FakeSynthesizer(seconds=0.1), limit=1)
    assert client.post(URL, json={"text": "ရေ"}).status_code == 200
    response = client.post(URL, json={"text": "ရေ"})
    assert response.status_code == 429
    assert "retry-after" in response.headers


def test_text_is_not_logged(make_client, caplog):
    caplog.set_level("DEBUG")
    make_client(FakeSynthesizer(seconds=0.1)).post(URL, json={"text": "လျှို့ဝှက် စာ"})
    assert "လျှို့ဝှက်" not in caplog.text
