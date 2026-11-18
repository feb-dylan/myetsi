"""Audio upload validation helpers (pure functions, no I/O).

Only container formats that browsers' MediaRecorder actually produces are accepted:
- webm (Chrome, Edge, Android Chrome)
- ogg  (Firefox)
- mp4  (Safari / iOS)
- wav  (testing and future tools)
"""

from enum import StrEnum


class AudioFormat(StrEnum):
    WEBM = "webm"
    OGG = "ogg"
    MP4 = "mp4"
    WAV = "wav"


# Declared Content-Type (without parameters) -> container format.
CONTENT_TYPES: dict[str, AudioFormat] = {
    "audio/webm": AudioFormat.WEBM,
    "audio/ogg": AudioFormat.OGG,
    "audio/mp4": AudioFormat.MP4,
    "audio/m4a": AudioFormat.MP4,
    "audio/x-m4a": AudioFormat.MP4,
    "audio/wav": AudioFormat.WAV,
    "audio/x-wav": AudioFormat.WAV,
    "audio/wave": AudioFormat.WAV,
}


def parse_content_type(header: str | None) -> str:
    """'audio/webm;codecs=opus' -> 'audio/webm'."""
    if not header:
        return ""
    return header.split(";", 1)[0].strip().lower()


def format_for_content_type(header: str | None) -> AudioFormat | None:
    return CONTENT_TYPES.get(parse_content_type(header))


def sniff_format(data: bytes) -> AudioFormat | None:
    """Identify the container from its first bytes (magic numbers)."""
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return AudioFormat.WEBM
    if data.startswith(b"OggS"):
        return AudioFormat.OGG
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return AudioFormat.WAV
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return AudioFormat.MP4
    return None
