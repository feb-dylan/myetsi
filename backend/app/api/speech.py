"""Speech endpoints.

Audio is sent as the raw request body (e.g. Content-Type: audio/webm) and read
in memory only. It is never written to disk and is discarded after the request.
"""

import logging
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.api.errors import api_error, error_responses
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, client_key
from app.schemas.speech import SynthesizeRequest, TranscriptionResponse, UploadResponse
from app.services.audio_processor import AudioError
from app.services.speech_to_text import SpeechToTextService
from app.services.text_to_speech import NothingToSayError, TextToSpeechService
from app.utils.audio import (
    CONTENT_TYPES,
    AudioFormat,
    format_for_content_type,
    parse_content_type,
    sniff_format,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/speech", tags=["speech"])


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return api_error(status_code, code, message)


@dataclass(frozen=True)
class ValidatedAudio:
    data: bytes
    format: AudioFormat
    content_type: str


async def read_limited_body(request: Request, max_bytes: int) -> bytes:
    """Read the body in memory, aborting as soon as it exceeds max_bytes."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise _error(413, "too_large", f"Audio exceeds {max_bytes} bytes.")

    buffer = bytearray()
    async for chunk in request.stream():
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise _error(413, "too_large", f"Audio exceeds {max_bytes} bytes.")
    return bytes(buffer)


async def validated_audio(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> ValidatedAudio:
    """Shared validation: allowed type, size limit, non-empty, content matches type."""
    content_type = request.headers.get("content-type")
    declared_format = format_for_content_type(content_type)
    if declared_format is None:
        raise _error(415, "unsupported_type", f"Unsupported audio type: {content_type!r}.")

    data = await read_limited_body(request, settings.max_upload_bytes)
    if not data:
        raise _error(400, "empty", "No audio received.")

    if sniff_format(data) != declared_format:
        raise _error(415, "content_mismatch", "Audio content does not match its declared type.")

    return ValidatedAudio(data, declared_format, parse_content_type(content_type))


def get_stt_service(request: Request, language: Literal["my", "en"] = "my") -> SpeechToTextService:
    """`?language=en` uses the English recognizer (Whisper); default Burmese."""
    stt = getattr(request.app.state, "stt_en" if language == "en" else "stt", None)
    if stt is None:
        raise _error(503, "asr_unavailable", "Speech recognition is not available right now.")
    return stt


_responses = error_responses


_AUDIO_BODY = {
    "requestBody": {
        "required": True,
        "content": {ct: {"schema": {"type": "string", "format": "binary"}} for ct in CONTENT_TYPES},
    }
}


@router.post(
    "/upload",
    response_model=UploadResponse,
    responses=_responses(400, 413, 415),
    openapi_extra=_AUDIO_BODY,
)
async def upload_audio(
    audio: Annotated[ValidatedAudio, Depends(validated_audio)],
) -> UploadResponse:
    """Phase 1 endpoint: validates audio and reports what was received."""
    return UploadResponse(
        status="received",
        format=audio.format,
        content_type=audio.content_type,
        size_bytes=len(audio.data),
    )


@router.post(
    "/transcribe",
    response_model=TranscriptionResponse,
    responses=_responses(400, 413, 415, 422, 500, 503),
    openapi_extra=_AUDIO_BODY,
)
async def transcribe_audio(
    stt: Annotated[SpeechToTextService, Depends(get_stt_service)],
    audio: Annotated[ValidatedAudio, Depends(validated_audio)],
) -> TranscriptionResponse:
    """Burmese (default) or English (`?language=en`) speech -> text."""
    try:
        # CPU-bound: run in a worker thread so the event loop stays responsive.
        result = await run_in_threadpool(stt.transcribe, audio.data, audio.format)
    except AudioError as exc:
        raise _error(422, exc.code, exc.message) from exc
    except Exception as exc:
        logger.exception("transcription failed")
        raise _error(500, "transcription_failed", "Speech recognition failed.") from exc

    return TranscriptionResponse(
        text=result.text,
        syllables=result.syllables,
        language="en" if result.language == "en" else "my",
        status="completed",
        duration_seconds=result.duration_seconds,
        processing_ms=result.processing_ms,
        engine=result.engine,
    )


def get_tts_service(request: Request, body: SynthesizeRequest) -> TextToSpeechService:
    """The voice for the request's language: MyanmarTTS ("my") or Piper ("en")."""
    tts = getattr(request.app.state, "tts_en" if body.language == "en" else "tts", None)
    if tts is None:
        raise _error(503, "tts_unavailable", "Speech synthesis is not available right now.")
    return tts


@router.post(
    "/synthesize",
    response_class=Response,
    responses={
        200: {"content": {"audio/wav": {}}, "description": "Mono 16-bit PCM WAV."},
        **_responses(422, 429, 500, 503),
    },
)
async def synthesize_speech(
    body: SynthesizeRequest,
    request: Request,
    tts: Annotated[TextToSpeechService, Depends(get_tts_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    """Burmese or English text -> WAV audio. Send one segment at a time."""
    text = body.text.strip()
    if not text:
        raise _error(422, "empty_text", "No text to speak.")
    if len(text) > settings.tts_max_chars:
        raise _error(
            422, "text_too_long", f"Text is longer than {settings.tts_max_chars} characters."
        )
    limiter: SlidingWindowLimiter = request.app.state.tts_limiter
    key = client_key(request)
    wait = limiter.retry_after(key)
    if wait is not None:
        raise api_error(429, "rate_limited", "Too many speech requests.", retry_after=wait)
    limiter.hit(key)

    try:
        result = await run_in_threadpool(tts.synthesize, text)
    except NothingToSayError as exc:
        raise _error(422, exc.code, "The text contains nothing to say.") from exc
    except Exception as exc:
        logger.exception("synthesis failed")
        raise _error(500, "synthesis_failed", "Speech synthesis failed.") from exc

    return Response(
        content=result.audio,
        media_type=result.media_type,
        headers={
            "X-Audio-Duration": str(result.duration_seconds),
            "X-Processing-Ms": str(result.processing_ms),
            "X-TTS-Engine": result.engine,
            "Cache-Control": "no-store",
        },
    )
