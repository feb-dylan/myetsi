"""Shared helpers for the {"detail": {"code", "message"}} error format."""

import math

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.schemas.errors import ErrorDetail, ErrorResponse


def api_error(
    status_code: int, code: str, message: str, *, retry_after: float | None = None
) -> HTTPException:
    headers = {"Retry-After": str(max(1, math.ceil(retry_after)))} if retry_after else None
    return HTTPException(
        status_code,
        detail=ErrorDetail(code=code, message=message).model_dump(),
        headers=headers,
    )


def error_responses(*codes: int) -> dict[int | str, dict[str, object]]:
    """OpenAPI `responses=` entry for the given status codes."""
    return {code: {"model": ErrorResponse} for code in codes}


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Pydantic validation errors in the same shape as every other error.

    The field list is kept for developers; the frontend only reads `code`. Input values are
    not echoed back (they may contain a student's question).
    """
    fields = [".".join(str(p) for p in err.get("loc", ())) for err in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "invalid_request",
                "message": f"Invalid request: {', '.join(fields) or 'body'}.",
            }
        },
    )
