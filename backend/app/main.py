"""FastAPI entry point."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    auth,
    braille,
    conversation,
    library,
    ocr,
    progress,
    session,
    speech,
    students,
    voice,
)
from app.api.errors import validation_error_handler
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import Passwords
from app.db.database import get_sessionmaker, session_scope
from app.db.migrate import upgrade_to_head
from app.db.seed import ensure_curriculum
from app.services.accounts import AuthService
from app.services.ai_tutor import AITutorService, build_language_model
from app.services.braille import BrailleService
from app.services.history import HistoryService
from app.services.llm.base import LLMError
from app.services.ocr import OcrService, tesseract_available
from app.services.rag.embedder import build_embedder
from app.services.speech_to_text import (
    SpeechToTextService,
    build_english_recognizer,
    build_recognizer,
)
from app.services.students import StudentService
from app.services.study_material import StudyMaterialService
from app.services.study_progress import StudyProgressService
from app.services.text_to_speech import (
    TextToSpeechService,
    build_english_synthesizer,
    build_synthesizer,
)
from app.services.textbook_retrieval import TextbookRetrievalService
from app.web import add_security_headers, mount_frontend

logger = logging.getLogger("app")
# Uvicorn configures only its own loggers; make app.* INFO logs (e.g. ASR load errors) visible.
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the models once at startup. If one fails, the API still runs and only that
    feature answers 503 (e.g. weights not downloaded)."""
    settings = get_settings()
    app.state.stt = None
    if settings.asr_engine != "none":
        try:
            app.state.stt = SpeechToTextService(build_recognizer(settings), settings)
            logger.info("ASR ready: %s", app.state.stt.recognizer.name)
        except Exception:
            logger.exception("ASR engine failed to load; transcription disabled")

    # Text-to-speech. Without it, answers are text only (read by the screen reader).
    app.state.tts = None
    if settings.tts_engine != "none":
        try:
            app.state.tts = TextToSpeechService(build_synthesizer(settings), settings)
            logger.info("TTS ready: %s", app.state.tts.synthesizer.name)
        except Exception:
            logger.exception("TTS engine failed to load; answers will be text only")

    # English questions and answers: Whisper (speech-to-text) and Piper (voice). Without
    # them, English still works by typing, with text answers.
    app.state.stt_en = None
    if settings.asr_en_engine != "none":
        try:
            app.state.stt_en = SpeechToTextService(build_english_recognizer(settings), settings)
            logger.info("English ASR ready: %s", app.state.stt_en.recognizer.name)
        except Exception:
            logger.exception("English ASR failed to load; English voice questions disabled")
    app.state.tts_en = None
    if settings.tts_en_engine != "none":
        try:
            app.state.tts_en = TextToSpeechService(build_english_synthesizer(settings), settings)
            logger.info("English TTS ready: %s", app.state.tts_en.synthesizer.name)
        except Exception:
            logger.exception("English TTS failed to load; English answers will be text only")

    # Image OCR (Tesseract + tessdata_best). Without it, image OCR returns 503 ocr_unavailable.
    app.state.ocr = None
    if settings.ocr_enabled and tesseract_available(
        tesseract_cmd=settings.ocr_tesseract_cmd, tessdata_dir=settings.ocr_tessdata_path
    ):
        app.state.ocr = OcrService(settings)
        logger.info("OCR ready: tesseract")
    elif settings.ocr_enabled:
        logger.info("OCR disabled: Tesseract with mya data not found")

    # Braille translation (liblouis Burmese tables + English UEB grade 1).
    app.state.braille = None
    try:
        app.state.braille = await run_in_threadpool(BrailleService)
        logger.info("Braille ready")
    except Exception:
        logger.exception("Braille tables failed to load; Braille export disabled")

    # Database (migrations + curriculum seed). Without it, accounts answer 503 and textbook
    # retrieval is off; guests can still use the tutor.
    database_ready = False
    try:
        await run_in_threadpool(init_database)
        database_ready = True
    except Exception:
        logger.exception("Database failed to start; accounts and textbook retrieval disabled")

    # Student accounts and learning history (Phase 7).
    app.state.auth = app.state.students = app.state.history = app.state.progress = None
    if database_ready:
        sessions = get_sessionmaker()
        passwords = Passwords(max_concurrent=settings.auth_max_concurrent_password_hashes)
        app.state.auth = AuthService(
            sessions, session_days=settings.auth_session_days, passwords=passwords
        )
        app.state.students = StudentService(sessions, passwords)
        app.state.history = HistoryService(sessions)
        app.state.progress = StudyProgressService(sessions)

    # Textbook retrieval (Phase 6). Without it the tutor still answers, but every answer is
    # marked as not checked against a textbook.
    app.state.retrieval = None
    if settings.rag_enabled and database_ready:
        try:
            app.state.retrieval = await run_in_threadpool(build_retrieval, settings)
        except Exception:
            logger.exception("Textbook retrieval failed to start; answers are not grounded")

    # AI tutor. If it is not configured (e.g. no LLM_API_KEY), the API still runs and the
    # tutor endpoint answers 503 llm_unavailable.
    app.state.tutor = None
    if settings.llm_provider != "none":
        try:
            app.state.tutor = AITutorService(
                build_language_model(settings), settings, app.state.retrieval
            )
            logger.info("AI tutor ready: %s", app.state.tutor.model.name)
        except LLMError as exc:
            logger.warning("AI tutor disabled: %s", exc.message)

    # Library: summaries and quizzes. Reading works without the AI; making new material
    # needs it (a background worker shares the tutor's app-wide limit).
    app.state.study = None
    if database_ready:
        app.state.study = StudyMaterialService(
            get_sessionmaker(),
            app.state.tutor.model if app.state.tutor is not None else None,
            overall_limit=app.state.tutor_limits.overall,
            seconds_between_requests=settings.study_seconds_between_requests,
            max_tokens=settings.study_max_tokens,
        )
        await app.state.study.start()
    try:
        yield
    finally:
        if app.state.study is not None:
            await app.state.study.stop()
        if app.state.tutor is not None:
            await app.state.tutor.aclose()


def init_database() -> None:
    """Migrate the database to the latest schema and seed grades/subjects."""
    upgrade_to_head()
    with session_scope() as session:
        ensure_curriculum(session)


def build_retrieval(settings: Settings) -> TextbookRetrievalService:
    """Load the embedder and the textbook index (the database is already migrated)."""
    embedder = None
    if settings.embedding_engine != "none":
        try:
            embedder = build_embedder(settings.embedding_engine, settings.embedding_model_path)
            logger.info("Embeddings ready: %s", embedder.name)
        except Exception:
            logger.exception("Embedding model failed to load; keyword search only")
    service = TextbookRetrievalService(
        get_sessionmaker(),
        embedder,
        top_k=settings.rag_top_k,
        min_similarity=settings.rag_min_similarity,
    )
    service.reload()
    return service


def create_app() -> FastAPI:
    settings = get_settings()
    # Production hides the interactive API docs (nobody needs them on the students' site).
    docs = (
        {}
        if not settings.is_production
        else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    )
    app = FastAPI(title="MyETSI API", version="0.9.0", lifespan=lifespan, **docs)
    app.state.stt = None
    app.state.stt_en = None
    app.state.tutor = None
    app.state.tts = None
    app.state.tts_en = None
    app.state.retrieval = None
    app.state.ocr = None
    app.state.braille = None
    app.state.ocr_limiter = SlidingWindowLimiter(settings.ocr_rate_limit_per_client_per_minute, 60)
    app.state.tts_limiter = SlidingWindowLimiter(settings.tts_rate_limit_per_client_per_minute, 60)
    app.state.tutor_limits = conversation.TutorLimits.from_settings(settings)
    app.state.auth = None
    app.state.students = None
    app.state.history = None
    app.state.progress = None
    app.state.study = None
    app.state.auth_policy = auth.AuthPolicy.from_settings(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # Same-origin in development (Vite proxy) and Phase 9 (this server also serves the
        # website), so no cross-site credentials are needed.
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )

    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.include_router(speech.router)
    app.include_router(ocr.router)
    app.include_router(conversation.router)
    app.include_router(session.router)
    app.include_router(auth.router)
    app.include_router(students.router)
    app.include_router(library.router)
    app.include_router(progress.router)
    app.include_router(braille.router)
    app.include_router(voice.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    add_security_headers(app)
    # Last: the website's catch-all route must not shadow any API route.
    dist = settings.frontend_dist_path
    if dist is not None and not mount_frontend(app, dist):
        logger.warning("FRONTEND_DIST_DIR has no index.html (%s): run `npm run build`", dist)

    return app


app = create_app()
