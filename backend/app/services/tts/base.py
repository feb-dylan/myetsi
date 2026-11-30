"""Speech synthesizer interface. Every TTS engine (MyanmarTTS, MMS, ...) implements this."""

from abc import ABC, abstractmethod

import numpy as np


class SpeechSynthesizer(ABC):
    #: Identifier reported in API responses and evaluation reports.
    name: str = "unknown"
    #: Sample rate of the waveform `synthesize` returns.
    sample_rate: int = 22_050
    #: Language the engine speaks ("my" Burmese, "en" English).
    language: str = "my"

    @abstractmethod
    def synthesize(self, text: str) -> np.ndarray:
        """Burmese text (one short segment) -> mono float32 waveform at `sample_rate`.

        Blocking and CPU-heavy: call from a worker thread. Returns an empty array when the
        text contains nothing the engine can pronounce.
        """
