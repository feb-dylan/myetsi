"""Speech endpoints.

Audio is sent as the raw request body (e.g. Content-Type: audio/webm) and read
in memory only. It is never written to disk and is discarded after the request.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.schemas.speech import ErrorDetail, UploadResponse
from app.utils.audio import CONTENT_TYPES, format_for_content_type, parse_content_type, sniff_format

router = APIRouter(prefix="/api/speech", tags=["speech"])


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code, detail=ErrorDetail(code=code, message=message).model_dump())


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


_ERROR_RESPONSES = {
    code: {"model": ErrorDetail, "description": desc}
    for code, desc in {
        400: "Empty audio",
        413: "Audio too large",
        415: "Unsupported or mismatched audio type",
    }.items()
}


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_200_OK,
    responses=_ERROR_RESPONSES,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                ct: {"schema": {"type": "string", "format": "binary"}} for ct in CONTENT_TYPES
            },
        }
    },
)
async def upload_audio(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UploadResponse:
    content_type = request.headers.get("content-type")
    declared_format = format_for_content_type(content_type)
    if declared_format is None:
        raise _error(415, "unsupported_type", f"Unsupported audio type: {content_type!r}.")

    data = await read_limited_body(request, settings.max_upload_bytes)
    if not data:
        raise _error(400, "empty", "No audio received.")

    if sniff_format(data) != declared_format:
        raise _error(415, "content_mismatch", "Audio content does not match its declared type.")

    # Phase 1: nothing else to do. Phase 2 will pass `data` to SpeechToTextService.
    return UploadResponse(
        status="received",
        format=declared_format,
        content_type=parse_content_type(content_type),
        size_bytes=len(data),
    )
