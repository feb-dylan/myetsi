"""Audio decoding and preprocessing for speech recognition.

Everything happens in memory: bytes in, float32 samples out. No temporary files.
Decoding uses PyAV (FFmpeg libraries bundled in the wheel), with the demuxer forced to
the format we already verified from the file's magic bytes, to limit attack surface.
"""

import io
from dataclasses import dataclass

import av
import numpy as np

from app.utils.audio import AudioFormat

TARGET_SAMPLE_RATE = 16_000

# PyAV/FFmpeg demuxer for each verified container format.
_DEMUXERS: dict[AudioFormat, str] = {
    AudioFormat.WEBM: "matroska",
    AudioFormat.OGG: "ogg",
    AudioFormat.MP4: "mp4",
    AudioFormat.WAV: "wav",
}

_FRAME_MS = 30
_EDGE_PADDING_S = 0.25
# Minimum voiced time. With 0.25 s padding on each side the engine still gets >= 0.8 s,
# above the freococo model's 0.5 s minimum input, while short one-word answers still pass.
MIN_SPEECH_SECONDS = 0.3


class AudioError(Exception):
    """Base class; `code` is the stable error code sent to the frontend."""

    code = "audio_error"
    message = "Audio could not be processed."

    def __init__(self, message: str | None = None):
        super().__init__(message or self.message)
        self.message = message or self.message


class AudioDecodeError(AudioError):
    code = "decode_failed"
    message = "The audio could not be decoded."


class AudioTooLongError(AudioError):
    code = "too_long"
    message = "The recording is longer than allowed."


class NoSpeechError(AudioError):
    code = "no_speech"
    message = "No speech was detected in the recording."


class AudioTooShortError(AudioError):
    code = "too_short"
    message = "The recording is too short."


@dataclass(frozen=True)
class ProcessedAudio:
    samples: np.ndarray  # float32, mono, TARGET_SAMPLE_RATE
    sample_rate: int
    duration_seconds: float  # original decoded length
    speech_seconds: float  # after trimming leading/trailing silence


def decode_audio(
    data: bytes,
    fmt: AudioFormat,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    max_seconds: float | None = None,
) -> np.ndarray:
    """Decode a container to mono float32 at `sample_rate`. Stops early if too long."""
    limit = int(max_seconds * sample_rate) if max_seconds else None
    chunks: list[np.ndarray] = []
    total = 0
    try:
        with av.open(io.BytesIO(data), mode="r", format=_DEMUXERS[fmt]) as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is None:
                raise AudioDecodeError("The file contains no audio track.")
            resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
            frames = (
                out for frame in container.decode(stream) for out in resampler.resample(frame)
            )
            for out in [*frames, *resampler.resample(None)]:
                arr = out.to_ndarray().reshape(-1).astype(np.float32, copy=False)
                chunks.append(arr)
                total += arr.size
                if limit is not None and total > limit:
                    raise AudioTooLongError()
    except AudioError:
        raise
    except (av.FFmpegError, ValueError, IndexError, EOFError) as exc:
        raise AudioDecodeError() from exc

    if total == 0:
        raise AudioDecodeError("The audio track is empty.")
    return np.concatenate(chunks)


def _frame_dbfs(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    frame = max(1, sample_rate * _FRAME_MS // 1000)
    n = samples.size // frame
    if n == 0:
        return np.array([-np.inf])
    frames = samples[: n * frame].reshape(n, frame)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    with np.errstate(divide="ignore"):
        return 20 * np.log10(rms)


def preprocess(
    samples: np.ndarray,
    *,
    sample_rate: int = TARGET_SAMPLE_RATE,
    silence_threshold_dbfs: float = -45.0,
    normalize: bool = True,
) -> ProcessedAudio:
    """Detect silence, trim silent edges, and peak-normalize."""
    duration = samples.size / sample_rate
    levels = _frame_dbfs(samples, sample_rate)
    voiced = np.flatnonzero(levels > silence_threshold_dbfs)
    if voiced.size == 0:
        raise NoSpeechError()

    frame = sample_rate * _FRAME_MS // 1000
    pad = int(_EDGE_PADDING_S * sample_rate)
    start = max(0, voiced[0] * frame - pad)
    end = min(samples.size, (voiced[-1] + 1) * frame + pad)
    trimmed = samples[start:end].astype(np.float32, copy=True)

    # Measure actual voiced time, without the edge padding.
    speech_seconds = (voiced[-1] + 1 - voiced[0]) * frame / sample_rate
    if speech_seconds < MIN_SPEECH_SECONDS:
        raise AudioTooShortError()

    if normalize:
        peak = float(np.max(np.abs(trimmed)))
        if peak > 1e-4:
            trimmed *= 0.9 / peak

    return ProcessedAudio(
        samples=trimmed,
        sample_rate=sample_rate,
        duration_seconds=duration,
        speech_seconds=speech_seconds,
    )
