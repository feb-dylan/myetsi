"""Whisper engine for English questions (faster-whisper / CTranslate2, int8 on the CPU).

The Burmese recognizer (freococo) can only output Burmese syllables, so English voice
questions use this engine instead. Weights: Systran/faster-whisper-small.en (MIT), pinned in
scripts/download_models.py. The model runs locally: no audio leaves the server.
"""

from pathlib import Path

import numpy as np

from app.services.asr.base import SpeechRecognizer

REQUIRED_FILES = ("model.bin", "config.json", "tokenizer.json")


class WhisperModelNotFoundError(FileNotFoundError):
    pass


class WhisperASR(SpeechRecognizer):
    sample_rate = 16_000
    language = "en"

    def __init__(self, model_dir: Path, *, num_threads: int | None = None, beam_size: int = 1):
        missing = [f for f in REQUIRED_FILES if not (model_dir / f).is_file()]
        if missing:
            raise WhisperModelNotFoundError(
                f"Whisper model files missing in {model_dir}: {', '.join(missing)}. "
                "Run `python -m scripts.download_models` in backend/."
            )
        from faster_whisper import WhisperModel

        self.name = f"whisper/{model_dir.name}"
        self.beam_size = beam_size
        self._model = WhisperModel(
            str(model_dir), device="cpu", compute_type="int8", cpu_threads=num_threads or 0
        )

    def recognize(self, samples: np.ndarray) -> list[str]:
        if samples.size < self.sample_rate // 2:  # < 0.5 s: nothing useful to hear
            return []
        segments, _info = self._model.transcribe(
            np.ascontiguousarray(samples, dtype=np.float32),
            language="en",
            beam_size=self.beam_size,
            # The audio is already trimmed by our own silence detection.
            vad_filter=False,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return [text] if text else []
