"""AI tutor endpoints.

The browser keeps the conversation and sends recent turns with each question. For guests
nothing is stored; signed-in students with "Save my history" on get the question and answer
saved as text (Phase 7). Questions and answers are never logged.
"""

import logging
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool

from app.api.auth import optional_account
from app.api.errors import api_error, error_responses
from app.core.config import Settings
from app.core.curriculum import SUBJECTS, SUPPORTED_GRADES
from app.core.rate_limit import SlidingWindowLimiter, client_key
from app.schemas.conversation import (
    AskRequest,
    AskResponse,
    CurriculumResponse,
    Source,
    SubjectInfo,
)
from app.services.accounts import AccountInfo
from app.services.ai_tutor import AITutorService, ConversationTurn, TutorInputError
from app.services.llm.base import (
    LLMError,
    LLMRateLimitedError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
)
from app.utils.speech_text import speech_segments

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ai", tags=["ai tutor"])

GLOBAL_KEY = "*"


@dataclass
class TutorLimits:
    per_client: SlidingWindowLimiter
    overall: SlidingWindowLimiter

    @classmethod
    def from_settings(cls, settings: Settings) -> "TutorLimits":
        return cls(
            per_client=SlidingWindowLimiter(settings.tutor_rate_limit_per_client_per_minute, 60),
            overall=SlidingWindowLimiter(settings.tutor_rate_limit_global_per_minute, 60),
        )


def get_tutor(request: Request) -> AITutorService:
    tutor = getattr(request.app.state, "tutor", None)
    if tutor is None:
        raise api_error(503, "llm_unavailable", "The AI tutor is not available right now.")
    return tutor


def consume_tutor_quota(limits: TutorLimits, key: str) -> tuple[str, float] | None:
    """Count one question. Returns (error code, seconds to wait) when a limit is reached.

    Shared by POST /api/ai/ask and the learning-session WebSocket, so both use one quota.
    """
    wait = limits.per_client.retry_after(key)
    if wait is not None:
        return "rate_limited", wait
    wait = limits.overall.retry_after(GLOBAL_KEY)
    if wait is not None:
        return "llm_rate_limited", wait
    limits.per_client.hit(key)
    limits.overall.hit(GLOBAL_KEY)
    return None


RATE_LIMIT_MESSAGES = {
    "rate_limited": "Too many questions. Please wait a moment.",
    "llm_rate_limited": "The AI tutor is busy. Please try again.",
}


def enforce_rate_limits(request: Request) -> None:
    limited = consume_tutor_quota(request.app.state.tutor_limits, client_key(request))
    if limited is not None:
        code, wait = limited
        raise api_error(429, code, RATE_LIMIT_MESSAGES[code], retry_after=wait)


@router.post(
    "/ask",
    response_model=AskResponse,
    responses=error_responses(422, 429, 500, 502, 503, 504),
)
async def ask(
    body: AskRequest,
    request: Request,
    tutor: Annotated[AITutorService, Depends(get_tutor)],
    account: Annotated[AccountInfo | None, Depends(optional_account)],
) -> AskResponse:
    """Burmese question (+ grade, subject, recent history) -> Burmese answer.

    Signed-in students with "Save my history" on also get the question and answer saved
    (`saved: true`); `conversation_id` is then the saved conversation's id."""
    enforce_rate_limits(request)
    history = [ConversationTurn(m.role, m.content) for m in body.history]
    try:
        result = await tutor.generate_answer(
            body.question, body.grade, body.subject, history, spoken=body.spoken
        )
    except TutorInputError as exc:
        raise api_error(422, exc.code, exc.message) from exc
    except LLMRateLimitedError as exc:
        raise api_error(
            429,
            exc.code,
            "The AI tutor is busy. Please try again.",
            retry_after=exc.retry_after_seconds or 60,
        ) from exc
    except LLMTimeoutError as exc:
        raise api_error(504, exc.code, exc.message) from exc
    except LLMUnavailableError as exc:
        raise api_error(503, exc.code, exc.message) from exc
    except (LLMResponseError, LLMError) as exc:
        raise api_error(502, exc.code, exc.message) from exc
    except Exception as exc:
        logger.exception("tutor failed")
        raise api_error(500, "llm_failed", "The AI tutor failed.") from exc

    sources = [Source(textbook=s.textbook, chapter=s.chapter, page=s.page) for s in result.sources]
    conversation_id = body.conversation_id
    saved_id = None
    store = getattr(request.app.state, "history", None)
    if account is not None and store is not None:
        try:
            saved_id = await run_in_threadpool(
                store.record_exchange,
                account.id,
                body.conversation_id,
                grade=body.grade,
                subject=body.subject,
                question=body.question,
                spoken=body.spoken,
                answer=result.answer,
                grounded=result.grounded,
                sources=[s.model_dump() for s in sources],
            )
        except Exception:  # saving must never cost the student their answer
            logger.exception("saving history failed")
    if saved_id is not None:
        conversation_id = saved_id

    return AskResponse(
        answer=result.answer,
        status="completed",
        saved=saved_id is not None,
        conversation_id=conversation_id,
        grounded=result.grounded,
        sources=sources,
        truncated=result.truncated,
        model=result.model,
        latency_ms=result.latency_ms,
        prompt_version=result.prompt_version,
        speech_segments=speech_segments(result.answer),
    )


@router.get("/curriculum", response_model=CurriculumResponse)
def curriculum(request: Request) -> CurriculumResponse:
    """Grades, subjects and available textbooks (for the frontend picker)."""
    retrieval = getattr(request.app.state, "retrieval", None)
    grade = SUPPORTED_GRADES[0]
    return CurriculumResponse(
        grades=list(SUPPORTED_GRADES),
        subjects=[
            SubjectInfo(
                id=s.id,
                name_en=s.name_en,
                name_my=s.name_my,
                textbooks=retrieval.textbook_titles(grade, s.id) if retrieval else [],
            )
            for s in SUBJECTS.values()
        ],
    )
