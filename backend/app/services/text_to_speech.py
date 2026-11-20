"""TextToSpeechService: Burmese text -> WAV audio.

The rest of the app talks only to this service. It hides text preparation, the concrete TTS
engine and audio encoding, so the engine can be swapped without changing the API or the
frontend.
"""

import io
import logging
import threading
import time
import wave
from dataclasses import dataclass

import numpy as np
import torch
import torchaudio

from app.core.config import Settings
from app.services.tts.base import SpeechSynthesizer
from app.utils.myanmar import is_myanmar_char
from app.utils.speech_text import prepare_for_speech, speech_segments

logger = logging.getLogger(__name__)

PEAK_LEVEL = 0.9


class NothingToSayError(ValueError):
    """The text contains nothing the engine can pronounce."""

    code = "nothing_to_say"


@dataclass(frozen=True)
class SynthesisResult:
    audio: bytes
    """Mono 16-bit PCM WAV."""
    media_type: str
    sample_rate: int
    duration_seconds: float
    processing_ms: int
    engine: str


def encode_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(pcm.tobytes())
    return buffer.getvalue()


class TextToSpeechService:
    def __init__(self, synthesizer: SpeechSynthesizer, settings: Settings):
        self.synthesizer = synthesizer
        self.settings = settings
        # CPU inference is heavy: a bounded number at a time.
        self._slots = threading.BoundedSemaphore(settings.max_concurrent_syntheses)

    @staticmethod
    def segments(text: str) -> list[str]:
        """Split an answer into short, speakable segments (see app.utils.speech_text)."""
        return speech_segments(text)

    def _postprocess(self, samples: np.ndarray) -> np.ndarray:
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0
        if peak > 0:
            # Raw model output can exceed 1.0 and would clip.
            samples = samples * (PEAK_LEVEL / peak)
        target = self.settings.tts_output_sample_rate
        if target != self.synthesizer.sample_rate:
            tensor = torch.from_numpy(np.ascontiguousarray(samples, dtype=np.float32))
            samples = torchaudio.functional.resample(
                tensor, self.synthesizer.sample_rate, target
            ).numpy()
        return samples

    def synthesize(self, text: str) -> SynthesisResult:
        """Blocking; call from a worker thread. Text should be one segment (a sentence)."""
        started = time.perf_counter()
        speech = prepare_for_speech(text)
        # Punctuation alone (e.g. what is left of "Hello!!!") has nothing to pronounce.
        if not any(is_myanmar_char(ch) or ch.isdigit() for ch in speech):
            raise NothingToSayError("The text contains nothing to say.")
        with self._slots:
            samples = self.synthesizer.synthesize(speech)
        if samples.size == 0:
            raise NothingToSayError("The text contains nothing to say.")
        samples = self._postprocess(samples)
        rate = self.settings.tts_output_sample_rate
        processing_ms = int((time.perf_counter() - started) * 1000)
        duration = samples.size / rate
        # Timing only: answer text is student data and is not logged.
        logger.info(
            "synthesized %.1fs audio in %d ms (%s)",
            duration,
            processing_ms,
            self.synthesizer.name,
        )
        return SynthesisResult(
            audio=encode_wav(samples, rate),
            media_type="audio/wav",
            sample_rate=rate,
            duration_seconds=round(duration, 2),
            processing_ms=processing_ms,
            engine=self.synthesizer.name,
        )


def build_synthesizer(settings: Settings) -> SpeechSynthesizer:
    """Create the configured engine. Imported lazily so tests never load torch models."""
    if settings.tts_engine == "myanmartts":
        from app.services.tts.myanmartts import MyanmarTTSEngine

        return MyanmarTTSEngine(
            settings.tts_model_path,
            steps=settings.tts_steps,
            cfg=settings.tts_cfg,
            length_scale=settings.tts_length_scale,
            num_threads=settings.tts_num_threads,
        )
    raise ValueError(f"Unknown TTS engine: {settings.tts_engine!r}")
