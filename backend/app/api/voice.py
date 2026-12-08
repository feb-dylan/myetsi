"""Voice command endpoints: speech -> local ASR -> deterministic command match."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool

from app.api.errors import api_error, error_responses
from app.api.speech import ValidatedAudio, get_stt_service, validated_audio
from app.core.rate_limit import SlidingWindowLimiter, client_key
from app.schemas.voice import VoiceCommandMatchRequest, VoiceCommandResponse
from app.services.audio_processor import AudioError
from app.services.speech_to_text import SpeechToTextService
from app.services.voice_commands import match_voice_command

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.post(
    "/command/match",
    response_model=VoiceCommandResponse,
    responses=error_responses(422),
)
async def match_command_text(body: VoiceCommandMatchRequest) -> VoiceCommandResponse:
    """Match an already-transcribed or typed command string to an app command."""
    cmd = match_voice_command(body.text)
    if cmd is None:
        return VoiceCommandResponse(recognized=False, transcript=body.text.strip())
    return VoiceCommandResponse(
        recognized=True,
        transcript=cmd.transcript,
        action=cmd.action,
        target=cmd.target,
        confidence=cmd.confidence,
    )


_voice_limiter = SlidingWindowLimiter(limit=60, window_seconds=60.0)


@router.post(
    "/command",
    response_model=VoiceCommandResponse,
    responses=error_responses(400, 413, 415, 422, 429, 500, 503),
)
async def recognize_voice_command(
    request: Request,
    audio: Annotated[ValidatedAudio, Depends(validated_audio)],
    stt: Annotated[SpeechToTextService, Depends(get_stt_service)],
    language: Annotated[Literal["my", "en"], Query()] = "my",
) -> VoiceCommandResponse:
    """Transcribe a spoken command with local ASR and match it to a system command."""
    key = client_key(request)
    wait = _voice_limiter.retry_after(key)
    if wait is not None:
        raise api_error(429, "rate_limited", "Too many voice commands.", retry_after=wait)
    _voice_limiter.hit(key)
    try:
        result = await run_in_threadpool(stt.transcribe, audio.data, audio.format)
    except AudioError as exc:
        raise api_error(422, exc.code, exc.message) from exc
    except Exception as exc:
        logger.exception("voice command transcription failed")
        raise api_error(500, "transcription_failed", "Speech recognition failed.") from exc

    cmd = match_voice_command(result.text)
    if cmd is None:
        return VoiceCommandResponse(
            recognized=False,
            transcript=result.text,
            language=language,
        )
    return VoiceCommandResponse(
        recognized=True,
        transcript=cmd.transcript,
        action=cmd.action,
        target=cmd.target,
        confidence=cmd.confidence,
        language=language,
    )
