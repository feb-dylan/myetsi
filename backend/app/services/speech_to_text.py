"""SpeechToTextService: audio bytes -> Burmese text.

The rest of the app talks only to this service. It hides decoding, preprocessing and the
concrete ASR engine, so the engine can be swapped (plan section 7.2) without changing
the API or the frontend.
"""

import logging
import threading
import time
from dataclasses import dataclass

from app.core.config import Settings
from app.services.asr.base import SpeechRecognizer
from app.services.audio_processor import NoSpeechError, decode_audio, preprocess
from app.utils.audio import AudioFormat
from app.utils.myanmar import join_syllables

logger = logging.getLogger(__name__)

# Browsers stop at exactly 60 s, but encoders can add a few hundred ms.
DURATION_GRACE_SECONDS = 2.0


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    syllables: list[str]
    language: str
    duration_seconds: float
    processing_ms: int
    engine: str


class SpeechToTextService:
    def __init__(self, recognizer: SpeechRecognizer, settings: Settings):
        self.recognizer = recognizer
        self.settings = settings
        # CPU inference is memory- and CPU-heavy: run a bounded number at a time.
        self._slots = threading.BoundedSemaphore(settings.max_concurrent_transcriptions)

    def transcribe(self, data: bytes, fmt: AudioFormat) -> TranscriptionResult:
        """Blocking; call from a worker thread. Raises AudioError subclasses."""
        started = time.perf_counter()
        samples = decode_audio(
            data,
            fmt,
            sample_rate=self.recognizer.sample_rate,
            max_seconds=self.settings.max_audio_seconds + DURATION_GRACE_SECONDS,
        )
        audio = preprocess(
            samples,
            sample_rate=self.recognizer.sample_rate,
            silence_threshold_dbfs=self.settings.silence_threshold_dbfs,
            normalize=self.settings.normalize_audio,
        )
        with self._slots:
            syllables = self.recognizer.recognize(audio.samples)

        text = join_syllables(syllables)
        if not text:
            raise NoSpeechError("No speech was recognized.")

        processing_ms = int((time.perf_counter() - started) * 1000)
        # Log timing only: transcripts are student data and are not logged.
        logger.info(
            "transcribed %.1fs audio in %d ms (%s)",
            audio.duration_seconds,
            processing_ms,
            self.recognizer.name,
        )
        return TranscriptionResult(
            text=text,
            syllables=syllables,
            language=self.recognizer.language,
            duration_seconds=round(audio.duration_seconds, 2),
            processing_ms=processing_ms,
            engine=self.recognizer.name,
        )


def build_recognizer(settings: Settings) -> SpeechRecognizer:
    """Create the configured engine. Imported lazily so tests never load torch models."""
    if settings.asr_engine == "freococo":
        from app.services.asr.freococo import FreococoASR

        return FreococoASR(settings.asr_model_path, num_threads=settings.asr_num_threads)
    raise ValueError(f"Unknown ASR engine: {settings.asr_engine!r}")


def build_english_recognizer(settings: Settings) -> SpeechRecognizer:
    """English questions (Whisper). Imported lazily so tests never load the model."""
    if settings.asr_en_engine == "whisper":
        from app.services.asr.whisper import WhisperASR

        return WhisperASR(
            settings.asr_en_model_path,
            num_threads=settings.asr_num_threads,
            beam_size=settings.asr_en_beam_size,
        )
    raise ValueError(f"Unknown English ASR engine: {settings.asr_en_engine!r}")
