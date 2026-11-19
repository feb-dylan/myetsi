import numpy as np
import pytest

from app.services.audio_processor import (
    AudioDecodeError,
    AudioTooLongError,
    AudioTooShortError,
    NoSpeechError,
    decode_audio,
    preprocess,
)
from app.utils.audio import AudioFormat
from tests.audio_fixtures import encode, silence, speechlike


@pytest.mark.parametrize("fmt", list(AudioFormat))
def test_decodes_every_browser_format_to_16k_mono(fmt):
    data = encode(speechlike(1.0), 16_000, fmt)
    samples = decode_audio(data, fmt)
    assert samples.dtype == np.float32
    assert samples.ndim == 1
    # Lossy codecs add a little padding; length must stay close to 1 s at 16 kHz.
    assert 15_000 <= samples.size <= 17_500


def test_resamples_48k_stereo_input():
    data = encode(speechlike(1.0, sample_rate=48_000), 48_000, AudioFormat.WEBM, channels=2)
    samples = decode_audio(data, AudioFormat.WEBM)
    assert 15_000 <= samples.size <= 17_500


def test_rejects_garbage_with_valid_magic_bytes():
    with pytest.raises(AudioDecodeError):
        decode_audio(b"\x1a\x45\xdf\xa3" + b"\x00" * 200, AudioFormat.WEBM)


def test_rejects_audio_longer_than_limit_without_decoding_everything():
    data = encode(speechlike(3.0), 16_000, AudioFormat.WAV)
    with pytest.raises(AudioTooLongError):
        decode_audio(data, AudioFormat.WAV, max_seconds=1.0)


def test_preprocess_detects_silence():
    with pytest.raises(NoSpeechError):
        preprocess(silence(2.0))


def test_preprocess_rejects_too_short_speech():
    with pytest.raises(AudioTooShortError):
        preprocess(np.concatenate([silence(1.0), speechlike(0.05), silence(1.0)]))


def test_preprocess_trims_silent_edges_and_normalizes():
    audio = np.concatenate([silence(2.0), speechlike(1.0, amplitude=0.05), silence(2.0)])
    result = preprocess(audio)
    assert result.duration_seconds == pytest.approx(5.0)
    assert 0.9 <= result.speech_seconds <= 1.1  # voiced time only, padding excluded
    assert result.samples.size / 16_000 == pytest.approx(1.5, abs=0.1)  # + 0.25 s each side
    assert float(np.max(np.abs(result.samples))) == pytest.approx(0.9, abs=1e-3)


def test_preprocess_can_skip_normalization():
    audio = speechlike(1.0, amplitude=0.05)
    result = preprocess(audio, normalize=False)
    assert float(np.max(np.abs(result.samples))) == pytest.approx(0.05, abs=1e-3)
