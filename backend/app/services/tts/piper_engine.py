"""Piper engine for English answers (ONNX, CPU).

MyanmarTTS can only pronounce Myanmar script, so English answers use this engine. Voice:
en_US-ljspeech-medium (rhasspy/piper-voices, trained on the public-domain LJ Speech
recordings), pinned in scripts/download_models.py. Runs locally.
"""

from pathlib import Path

import numpy as np

from app.services.tts.base import SpeechSynthesizer


class PiperModelNotFoundError(FileNotFoundError):
    pass


def find_voice(model_dir: Path) -> Path:
    """The .onnx voice inside the download folder (the repo keeps its nested layout)."""
    voices = sorted(model_dir.rglob("*.onnx")) if model_dir.is_dir() else []
    if not voices or not voices[0].with_suffix(".onnx.json").is_file():
        raise PiperModelNotFoundError(
            f"Piper voice (.onnx + .onnx.json) missing in {model_dir}. "
            "Run `python -m scripts.download_models` in backend/."
        )
    return voices[0]


class PiperEngine(SpeechSynthesizer):
    language = "en"

    def __init__(self, model_dir: Path, *, length_scale: float = 1.0):
        from piper import PiperVoice, SynthesisConfig

        voice_path = find_voice(model_dir)
        self.name = f"piper/{voice_path.stem}"
        self._voice = PiperVoice.load(voice_path)
        self.sample_rate = int(self._voice.config.sample_rate)
        self._config = SynthesisConfig(length_scale=length_scale)

    def synthesize(self, text: str) -> np.ndarray:
        chunks = [
            chunk.audio_float_array.astype(np.float32).reshape(-1)
            for chunk in self._voice.synthesize(text, syn_config=self._config)
        ]
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
