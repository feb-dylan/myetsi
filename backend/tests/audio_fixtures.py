"""Generate small audio files in memory for tests (no fixtures on disk needed)."""

import io

import av
import numpy as np

from app.utils.audio import AudioFormat

# container format name, codec, encoder sample rate
_ENCODERS: dict[AudioFormat, tuple[str, str, int]] = {
    AudioFormat.WEBM: ("webm", "libopus", 48_000),  # what Chrome/Android record
    AudioFormat.OGG: ("ogg", "libopus", 48_000),  # Firefox
    AudioFormat.MP4: ("mp4", "aac", 48_000),  # Safari
    AudioFormat.WAV: ("wav", "pcm_s16le", 16_000),
}


def encode(samples: np.ndarray, sample_rate: int, fmt: AudioFormat, channels: int = 1) -> bytes:
    """Encode mono float32 samples into a real container file."""
    container_name, codec, rate = _ENCODERS[fmt]
    if sample_rate != rate:
        src = av.AudioFrame.from_ndarray(
            samples.astype(np.float32).reshape(1, -1), format="flt", layout="mono"
        )
        src.sample_rate = sample_rate
        resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
        samples = np.concatenate(
            [
                f.to_ndarray().reshape(-1)
                for f in [*resampler.resample(src), *resampler.resample(None)]
            ]
        )
    layout = "stereo" if channels == 2 else "mono"
    buf = io.BytesIO()
    with av.open(buf, mode="w", format=container_name) as out:
        stream = out.add_stream(codec, rate=rate, layout=layout)
        frame_size = stream.codec_context.frame_size or 1024
        pcm = np.tile(samples.astype(np.float32), (channels, 1))
        fmt_name = "fltp" if codec in ("libopus", "aac") else "s16"
        pts = 0
        for start in range(0, pcm.shape[1], frame_size):
            chunk = pcm[:, start : start + frame_size]
            if fmt_name == "s16":
                data = (np.clip(chunk, -1, 1) * 32767).astype(np.int16).T.reshape(1, -1)
                frame = av.AudioFrame.from_ndarray(data, format="s16", layout=layout)
            else:
                frame = av.AudioFrame.from_ndarray(
                    np.ascontiguousarray(chunk), format="fltp", layout=layout
                )
            frame.sample_rate = rate
            frame.pts = pts
            pts += chunk.shape[1]
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return buf.getvalue()


def speechlike(seconds: float, sample_rate: int = 16_000, amplitude: float = 0.3) -> np.ndarray:
    """Amplitude-modulated tone: loud enough to pass silence detection."""
    t = np.arange(int(seconds * sample_rate)) / sample_rate
    envelope = 0.5 * (1 + np.sin(2 * np.pi * 3 * t))
    return (amplitude * envelope * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(seconds: float, sample_rate: int = 16_000) -> np.ndarray:
    return np.zeros(int(seconds * sample_rate), dtype=np.float32)


def decode_any(data: bytes, sample_rate: int = 16_000) -> np.ndarray:
    """Decode any file FFmpeg understands (used to read the model's example.mp3)."""
    with av.open(io.BytesIO(data)) as container:
        resampler = av.AudioResampler(format="flt", layout="mono", rate=sample_rate)
        frames = [
            o for fr in container.decode(audio=0) for o in resampler.resample(fr)
        ] + resampler.resample(None)
    return np.concatenate([f.to_ndarray().reshape(-1) for f in frames])
