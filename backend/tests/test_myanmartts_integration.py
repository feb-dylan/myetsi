"""Real MyanmarTTS model (skipped when the weights are not downloaded)."""

import numpy as np
import pytest

from app.core.config import Settings
from app.services.tts.myanmartts_model import SYMBOLS, text_to_ids

settings = Settings(_env_file=None)
MODEL_DIR = settings.tts_model_path
needs_model = pytest.mark.skipif(
    not (MODEL_DIR / "model_fp16.safetensors").is_file(),
    reason="MyanmarTTS weights not downloaded (python -m scripts.download_models)",
)


def test_symbol_table_matches_published_vocab():
    # vocab.txt from the model repo: 98 tokens, pad first, space last.
    assert len(SYMBOLS) == 98
    assert SYMBOLS[0] == "_"
    assert SYMBOLS[-1] == " "
    assert "ဎ" not in SYMBOLS  # not in the published vocabulary


def test_text_to_ids_intersperses_blanks_and_drops_unknown():
    ids = text_to_ids("က A ခ")  # "A" dropped, spaces collapsed
    assert ids[0::2] == [0] * (len(ids) // 2 + 1)
    assert [SYMBOLS[i] for i in ids[1::2]] == ["က", " ", "ခ"]


@pytest.fixture(scope="module")
def engine():
    from app.services.tts.myanmartts import MyanmarTTSEngine

    return MyanmarTTSEngine(MODEL_DIR, steps=4)


@pytest.mark.slow
@needs_model
def test_real_model_speaks(engine):
    audio = engine.synthesize("မင်္ဂလာပါ။")
    assert audio.dtype == np.float32
    seconds = audio.size / engine.sample_rate
    assert 0.3 < seconds < 5
    assert np.abs(audio).max() > 0.01  # not silence


@pytest.mark.slow
@needs_model
def test_real_model_is_repeatable(engine):
    a = engine.synthesize("ရေ ဆိုတာ ဘာလဲ။")
    b = engine.synthesize("ရေ ဆိုတာ ဘာလဲ။")
    assert np.allclose(a, b)


@pytest.mark.slow
@needs_model
def test_real_model_nothing_to_say(engine):
    assert engine.synthesize("Hello").size == 0
