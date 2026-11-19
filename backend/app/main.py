"""FastAPI entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import speech
from app.core.config import get_settings
from app.services.speech_to_text import SpeechToTextService, build_recognizer

logger = logging.getLogger("app")
# Uvicorn configures only its own loggers; make app.* INFO logs (e.g. ASR load errors) visible.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the ASR model once at startup. If it fails, the API still runs and
    /api/speech/transcribe answers 503 asr_unavailable (e.g. weights not downloaded)."""
    settings = get_settings()
    app.state.stt = None
    if settings.asr_engine != "none":
        try:
            app.state.stt = SpeechToTextService(build_recognizer(settings), settings)
            logger.info("ASR ready: %s", app.state.stt.recognizer.name)
        except Exception:
            logger.exception("ASR engine failed to load; transcription disabled")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="MyETSI API", version="0.2.0", lifespan=lifespan)
    app.state.stt = None

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    app.include_router(speech.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
