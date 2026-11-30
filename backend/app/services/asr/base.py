"""Speech recognizer interface. Every ASR engine (freococo, Whisper, ...) implements this."""

from abc import ABC, abstractmethod

import numpy as np


class SpeechRecognizer(ABC):
    #: Identifier reported in API responses and evaluation reports.
    name: str = "unknown"
    #: Sample rate the engine expects; the service resamples to it.
    sample_rate: int = 16_000
    #: Language the engine recognizes ("my" Burmese, "en" English).
    language: str = "my"

    @abstractmethod
    def recognize(self, samples: np.ndarray) -> list[str]:
        """Return recognized tokens (Burmese syllables) for mono float32 samples."""
