"""Real model tests. Skipped when weights are not downloaded
(run `python -m scripts.download_models` first)."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.utils.audio import AudioFormat
from tests.audio_fixtures import decode_any, encode

MODEL_DIR = Settings().asr_model_path
EXAMPLE = MODEL_DIR / "example.mp3"
# Reference transcript published on the model card for example.mp3.
EXPECTED = "စစ် ကောင် စီ အ တွက် လေ ယာဉ် ဆီ ရောင်း ချ ဖြန့် ဖြူး ပေး နေ တဲ့ လူ".split()

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not (MODEL_DIR / "model.safetensors").is_file(), reason="ASR model not downloaded"
    ),
]


@pytest.fixture(scope="module")
def service():
    from app.services.speech_to_text import SpeechToTextService, build_recognizer

    settings = Settings()
    return SpeechToTextService(build_recognizer(settings), settings)


@pytest.fixture(scope="module")
def example_samples():
    return decode_any(Path(EXAMPLE).read_bytes())


def test_matches_model_card_example(service, example_samples):
    assert service.recognizer.recognize(example_samples) == EXPECTED


@pytest.mark.parametrize("fmt", list(AudioFormat))
def test_full_pipeline_in_every_browser_format(service, example_samples, fmt):
    result = service.transcribe(encode(example_samples, 16_000, fmt), fmt)
    assert result.syllables == EXPECTED
    assert result.text == "".join(EXPECTED)
    assert result.engine == "freococo/freococo-myanmar_asr"
