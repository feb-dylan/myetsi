"""Image OCR endpoint (Computer Vision: photo of a textbook page -> text).

Images are sent as the raw request body (Content-Type: image/png | image/jpeg | image/webp),
processed strictly in memory, and discarded immediately. Extracted text is never logged.
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool

from app.api.errors import api_error, error_responses
from app.api.speech import read_limited_body
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, client_key
from app.schemas.ocr import OcrResponse
from app.services.ocr import (
    IMAGE_CONTENT_TYPES,
    OcrError,
    OcrService,
    format_for_image_content_type,
    sniff_image_format,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ocr", tags=["ocr"])

_IMAGE_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            ct: {"schema": {"type": "string", "format": "binary"}} for ct in IMAGE_CONTENT_TYPES
        },
    }
}


def get_ocr_service(request: Request) -> OcrService:
    ocr = getattr(request.app.state, "ocr", None)
    if ocr is None:
        raise api_error(
            503, "ocr_unavailable", "Image text recognition is not available right now."
        )
    return ocr


@router.post(
    "/extract",
    response_model=OcrResponse,
    responses=error_responses(400, 413, 415, 422, 429, 500, 503),
    openapi_extra=_IMAGE_BODY,
)
async def extract_image_text(
    request: Request,
    ocr: Annotated[OcrService, Depends(get_ocr_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    language: Annotated[Literal["auto", "my", "en"], Query()] = "auto",
) -> OcrResponse:
    """Extract Burmese and/or English text from an uploaded page image."""
    content_type = request.headers.get("content-type")
    declared = format_for_image_content_type(content_type)
    if declared is None:
        raise api_error(415, "unsupported_type", f"Unsupported image type: {content_type!r}.")

    data = await read_limited_body(request, settings.ocr_max_image_bytes)
    if not data:
        raise api_error(400, "empty", "No image received.")
    if sniff_image_format(data) != declared:
        raise api_error(415, "content_mismatch", "Image content does not match its declared type.")

    limiter: SlidingWindowLimiter | None = getattr(request.app.state, "ocr_limiter", None)
    if limiter is not None:
        key = client_key(request)
        wait = limiter.retry_after(key)
        if wait is not None:
            raise api_error(429, "rate_limited", "Too many image requests.", retry_after=wait)
        limiter.hit(key)

    try:
        result = await run_in_threadpool(ocr.extract, data, lang_hint=language)
    except OcrError as exc:
        status = 503 if exc.code == "ocr_unavailable" else 422
        raise api_error(status, exc.code, exc.message) from exc
    except Exception as exc:
        logger.exception("image OCR failed")
        raise api_error(500, "ocr_failed", "Image text recognition failed.") from exc

    return OcrResponse(
        text=result.text,
        language=result.language,
        processing_ms=result.processing_ms,
        engine=result.engine,
    )
