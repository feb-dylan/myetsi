"""WebSocket learning session: the whole voice loop over one connection (plan Phase 5).

    student audio --> speech-to-text --> AI tutor --> text-to-speech --> audio segments

Protocol (JSON text frames; audio as binary frames):

Client -> server
    {"type": "start", "grade": 12, "subject": "biology", "history": [...]}
        Must come first. `history` (optional) restores a conversation after a reconnect:
        the browser keeps it in sessionStorage.
        `conversation_id` (optional, signed-in students): keep adding to this saved
        conversation (after a reconnect, or "continue" from the history page). Ignored if it
        is not this student's.
        `speak` (optional, default true): false = text answers only, no speech synthesis
        (e.g. the student prefers their own screen reader voice).
        `language` (optional, default "my"): "my" Burmese or "en" English, for spoken
        questions (Burmese ASR or Whisper), answers, the textbook searched and the voice.
        `mode` (optional, default "book"): "book" answers from the textbook, "free" answers
        general-knowledge questions without it.
    {"type": "set_subject", "subject": "physics"}
    {"type": "set_language", "language": "en"}
    {"type": "set_mode", "mode": "free"}
    {"type": "set_speak", "speak": false}
    {"type": "ask_text", "question": "...", "turn": 7}
    {"type": "ask_audio", "mime": "audio/webm", "turn": 8}   then ONE binary frame (recording)
        `turn` is chosen by the client (increasing); every reply about that question carries
        it, so the client can ignore messages from a turn it has abandoned.
    {"type": "cancel"}       stop the current turn (e.g. student starts a new recording)
    {"type": "reset"}        new conversation: cancel and forget the history
    {"type": "ping"}

Server -> client (every turn message carries "turn", so the client can drop stale ones)
    {"type": "ready", "session_id", "asr", "tts", "asr_en", "tts_en", "tutor", "signed_in",
     "saving", "conversation_id", "language", "mode"}
        `saving`: this student's questions and answers are saved (signed in and "Save my
        history" on). `conversation_id`: the saved conversation being continued, or null.
    {"type": "status", "turn", "stage": "transcribing" | "thinking" | "speaking"}
    {"type": "transcript", "turn", "text"}
    {"type": "answer", "turn", "answer", "truncated", "grounded", "segments", "language",
     "mode"}
    {"type": "audio", "turn", "index", "total", "duration"}   followed by ONE binary WAV frame
    {"type": "audio_error", "turn", "index", "code"}   speech failed; the text answer stands
    {"type": "saved", "turn", "conversation_id"}   the question and answer were saved
    {"type": "done", "turn", "timings"}   timings: stage durations in ms (see TurnTimer)
    {"type": "cancelled", "turn"}
    {"type": "error", "turn", "code", "retry_after"?}
    {"type": "pong"}

A new question while a turn is running cancels that turn (interrupt). For guests the server
keeps the history only for the life of the connection; nothing is stored. Signed-in students
(login cookie, Phase 7) with "Save my history" on get each question and answer saved as text
and a study session recorded; recordings are never stored. Audio, questions and answers are
never logged.
"""

import asyncio
import json
import logging
import time
import uuid
from contextlib import contextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from app.api.conversation import consume_tutor_quota
from app.core.config import Settings, get_settings
from app.core.curriculum import SUPPORTED_GRADES, Language, Mode, SubjectId
from app.core.origins import origin_allowed
from app.core.rate_limit import client_key
from app.schemas.conversation import MAX_HISTORY_ITEMS, MAX_MESSAGE_CHARS, HistoryMessage
from app.services.accounts import AccountInfo
from app.services.ai_tutor import AITutorService, ConversationTurn, TutorInputError
from app.services.audio_processor import AudioError
from app.services.history import HistoryService
from app.services.llm.base import LLMError, LLMRateLimitedError
from app.services.speech_to_text import SpeechToTextService
from app.services.text_to_speech import NothingToSayError, TextToSpeechService
from app.utils.audio import AudioFormat, format_for_content_type, sniff_format

logger = logging.getLogger(__name__)
router = APIRouter()

PATH = "/ws/learning-session"
MAX_TEXT_FRAME_BYTES = 512 * 1024
IDLE_TIMEOUT_SECONDS = 600
#: History kept per connection (the tutor itself sends only the most recent turns).
MAX_SESSION_HISTORY = 40


# --- Incoming messages ----------------------------------------------------------------------


class StartMessage(BaseModel):
    type: Literal["start"]
    grade: int
    subject: SubjectId
    history: list[HistoryMessage] = Field(default_factory=list, max_length=MAX_HISTORY_ITEMS)
    speak: bool = True
    conversation_id: uuid.UUID | None = None
    language: Language = "my"
    mode: Mode = "book"


class SetLanguageMessage(BaseModel):
    type: Literal["set_language"]
    language: Language


class SetModeMessage(BaseModel):
    type: Literal["set_mode"]
    mode: Mode


class SetSpeakMessage(BaseModel):
    type: Literal["set_speak"]
    speak: bool


class SetSubjectMessage(BaseModel):
    type: Literal["set_subject"]
    subject: SubjectId


class AskTextMessage(BaseModel):
    type: Literal["ask_text"]
    question: str = Field(max_length=MAX_MESSAGE_CHARS)
    turn: int | None = Field(default=None, ge=0)


class AskAudioMessage(BaseModel):
    type: Literal["ask_audio"]
    mime: str = Field(max_length=100)
    turn: int | None = Field(default=None, ge=0)


class SimpleMessage(BaseModel):
    type: Literal["cancel", "reset", "ping"]


ClientMessage = Annotated[
    StartMessage
    | SetSubjectMessage
    | SetSpeakMessage
    | SetLanguageMessage
    | SetModeMessage
    | AskTextMessage
    | AskAudioMessage
    | SimpleMessage,
    Field(discriminator="type"),
]
_parse_message = TypeAdapter(ClientMessage).validate_python


class TurnTimer:
    """Stage timings of one question (Phase 8.4), measured on the server.

    asr_ms: speech recognition. tutor_ms: textbook search + language model.
    answer_ms: from the start of the turn until the text answer was ready.
    tts_ms: total speech synthesis time. first_audio_ms: until the first spoken sentence was
    sent (what the student waits for). total_ms: the whole turn. audio_bytes: recording size.
    """

    def __init__(self, audio_bytes: int = 0):
        self._start = time.perf_counter()
        self._values: dict[str, float] = {"audio_bytes": audio_bytes} if audio_bytes else {}

    def _elapsed_ms(self) -> int:
        return round((time.perf_counter() - self._start) * 1000)

    def mark(self, name: str, *, once: bool = False) -> None:
        if once and name in self._values:
            return
        self._values[name] = self._elapsed_ms()

    def add(self, name: str, value: float) -> None:
        self._values[name] = self._values.get(name, 0) + value

    @contextmanager
    def stage(self, name: str):
        started = time.perf_counter()
        try:
            yield
        finally:
            self.add(name, (time.perf_counter() - started) * 1000)

    def result(self) -> dict[str, float]:
        return {
            k: round(v, 1) if k == "audio_seconds" else round(v) for k, v in self._values.items()
        }


class TurnError(Exception):
    def __init__(self, code: str, retry_after: float | None = None):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


# --- Session --------------------------------------------------------------------------------


class LearningSession:
    def __init__(self, ws: WebSocket, settings: Settings, account: AccountInfo | None = None):
        self.ws = ws
        self.account = account
        # Saved history (Phase 7): only for signed-in students.
        self.store: HistoryService | None = (
            getattr(ws.app.state, "history", None) if account else None
        )
        self.saving = False
        self.conversation_id: uuid.UUID | None = None
        self.study_id: uuid.UUID | None = None
        self.settings = settings
        self.state = ws.app.state
        self.session_id = uuid.uuid4().hex[:12]
        self.client = client_key(ws)
        self.started = False
        self.grade = SUPPORTED_GRADES[0]
        self.subject: SubjectId = "myanmar"
        self.history: list[ConversationTurn] = []
        self.speak_answers = True
        self.language: Language = "my"
        self.mode: Mode = "book"
        self.turn = 0
        self.task: asyncio.Task[None] | None = None
        self.task_turn = 0
        self.awaiting_audio: AudioFormat | None = None
        self.awaiting_turn: int | None = None
        self._send_lock = asyncio.Lock()
        self.closed = False

    # -- sending --

    async def send(self, message: dict[str, Any], binary: bytes | None = None) -> None:
        """Send a JSON message (and its binary payload right after it, never interleaved)."""
        if self.closed:
            return
        try:
            async with self._send_lock:
                await self.ws.send_text(json.dumps(message, ensure_ascii=False))
                if binary is not None:
                    await self.ws.send_bytes(binary)
        except (WebSocketDisconnect, RuntimeError):
            self.closed = True

    async def send_error(self, code: str, turn: int | None = None, **extra: Any) -> None:
        await self.send({"type": "error", "turn": turn, "code": code, **extra})

    # -- main loop --

    async def run(self) -> None:
        logger.info("session %s opened", self.session_id)
        try:
            while not self.closed:
                try:
                    message = await asyncio.wait_for(self.ws.receive(), IDLE_TIMEOUT_SECONDS)
                except TimeoutError:
                    await self.ws.close(code=1000, reason="idle")
                    break
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    await self.on_binary(message["bytes"])
                elif message.get("text") is not None:
                    await self.on_text(message["text"])
        except WebSocketDisconnect:
            pass
        finally:
            self.closed = True
            await self.cancel_turn(notify=False)
            await self.end_study()
            logger.info("session %s closed after %d turns", self.session_id, self.turn)

    # -- saved history (signed-in students) --

    async def _store_call(self, method, *args, **kwargs):
        """Run a history-store call off the event loop. Saving must never break the
        learning session: failures are logged (without content) and ignored."""
        if self.store is None or self.account is None:
            return None
        try:
            return await run_in_threadpool(method, self.account.id, *args, **kwargs)
        except Exception:
            logger.exception("session %s: saving history failed", self.session_id)
            return None

    async def end_study(self) -> None:
        """Close the current study session. The next saved question opens a new one, so
        visits (and reconnects) without questions leave no empty sessions behind."""
        study_id, self.study_id = self.study_id, None
        if self.store is not None and study_id is not None:
            await self._store_call(self.store.end_study_session, study_id)

    async def save_exchange(self, turn: int, question: str, spoken: bool, answer) -> None:
        if self.store is None or not self.saving:
            return
        conversation_id = await self._store_call(
            self.store.record_exchange,
            self.conversation_id,
            grade=self.grade,
            subject=self.subject,
            question=question,
            spoken=spoken,
            answer=answer.answer,
            grounded=answer.grounded,
            sources=[
                {"textbook": s.textbook, "chapter": s.chapter, "page": s.page}
                for s in answer.sources
            ],
        )
        if conversation_id is None:  # failed, or saving was turned off in Settings
            return
        self.conversation_id = conversation_id
        if self.study_id is None:  # first saved question of this subject on this connection
            self.study_id = await self._store_call(
                self.store.start_study_session, self.grade, self.subject
            )
        if self.study_id is not None:
            await self._store_call(self.store.count_question, self.study_id)
        await self.send({"type": "saved", "turn": turn, "conversation_id": str(conversation_id)})

    async def on_text(self, raw: str) -> None:
        if len(raw.encode("utf-8")) > MAX_TEXT_FRAME_BYTES:
            await self.send_error("bad_message")
            return
        try:
            message = _parse_message(json.loads(raw))
        except (ValueError, ValidationError):
            # Never echo the content back (it may contain the student's question).
            await self.send_error("bad_message")
            return

        if isinstance(message, SimpleMessage) and message.type == "ping":
            await self.send({"type": "pong"})
            return
        if isinstance(message, StartMessage):
            await self.on_start(message)
            return
        if not self.started:
            await self.send_error("session_not_started")
            return

        if isinstance(message, SetSpeakMessage):
            self.speak_answers = message.speak
            await self.send({"type": "speak", "speak": self.speak_answers})
        elif isinstance(message, SetLanguageMessage):
            self.language = message.language
            await self.send({"type": "language", "language": self.language})
        elif isinstance(message, SetModeMessage):
            self.mode = message.mode
            await self.send({"type": "mode", "mode": self.mode})
        elif isinstance(message, SetSubjectMessage):
            changed = message.subject != self.subject
            self.subject = message.subject
            if changed:
                await self.end_study()  # the next question starts a session for the new subject
            await self.send({"type": "subject", "subject": self.subject})
        elif isinstance(message, AskTextMessage):
            self.awaiting_audio = None
            await self.start_turn(self.next_turn(message.turn), question=message.question)
        elif isinstance(message, AskAudioMessage):
            turn = self.next_turn(message.turn)
            fmt = format_for_content_type(message.mime)
            if fmt is None:
                await self.send_error("unsupported_type", turn)
                return
            self.awaiting_audio, self.awaiting_turn = fmt, turn
        elif message.type == "cancel":
            await self.cancel_turn(notify=True)
        elif message.type == "reset":
            await self.cancel_turn(notify=False)
            self.history = []
            self.conversation_id = None  # the next answer starts a new saved conversation
            await self.send({"type": "reset"})

    async def on_start(self, message: StartMessage) -> None:
        if message.grade not in SUPPORTED_GRADES:
            await self.send_error("unsupported_grade")
            return
        self.grade = message.grade
        self.subject = message.subject
        self.speak_answers = message.speak
        self.language = message.language
        self.mode = message.mode
        self.history = [
            ConversationTurn(m.role, m.content) for m in message.history if m.content.strip()
        ][-MAX_SESSION_HISTORY:]
        if self.store is not None:
            self.saving = bool(await self._store_call(self.store.saving_enabled))
            requested = message.conversation_id
            owned = requested is not None and bool(
                await self._store_call(self.store.owns, requested)
            )
            self.conversation_id = requested if owned else None
            await self.end_study()  # a repeated `start` closes any open study session
        self.started = True
        await self.send(
            {
                "type": "ready",
                "session_id": self.session_id,
                "asr": self.state.stt is not None,
                "tts": self.state.tts is not None,
                "asr_en": getattr(self.state, "stt_en", None) is not None,
                "tts_en": getattr(self.state, "tts_en", None) is not None,
                "tutor": self.state.tutor is not None,
                "max_audio_bytes": self.settings.max_upload_bytes,
                "signed_in": self.account is not None,
                "saving": self.saving,
                "conversation_id": str(self.conversation_id) if self.conversation_id else None,
                "language": self.language,
                "mode": self.mode,
            }
        )

    def next_turn(self, requested: int | None) -> int:
        self.turn = requested if requested is not None and requested > self.turn else self.turn + 1
        return self.turn

    async def on_binary(self, data: bytes) -> None:
        fmt, self.awaiting_audio = self.awaiting_audio, None
        turn = self.awaiting_turn
        if fmt is None or turn is None or not self.started:
            await self.send_error("bad_message")
            return
        if not data:
            await self.send_error("empty", turn)
            return
        if len(data) > self.settings.max_upload_bytes:
            await self.send_error("too_large", turn)
            return
        if sniff_format(data) != fmt:
            await self.send_error("content_mismatch", turn)
            return
        await self.start_turn(turn, audio=(data, fmt))

    # -- turns --

    async def cancel_turn(self, *, notify: bool) -> None:
        task, self.task = self.task, None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
            if notify:
                await self.send({"type": "cancelled", "turn": self.task_turn})

    async def start_turn(
        self,
        turn: int,
        *,
        question: str | None = None,
        audio: tuple[bytes, AudioFormat] | None = None,
    ) -> None:
        # A new question interrupts the previous turn (its audio is no longer wanted).
        await self.cancel_turn(notify=True)
        limited = consume_tutor_quota(self.state.tutor_limits, self.client)
        if limited is not None:
            code, wait = limited
            await self.send_error(code, turn, retry_after=max(1, round(wait)))
            return
        self.task_turn = turn
        self.task = asyncio.create_task(self.run_turn(turn, question, audio))

    async def run_turn(
        self, turn: int, question: str | None, audio: tuple[bytes, AudioFormat] | None
    ) -> None:
        stage = "transcribing" if audio else "thinking"
        timer = TurnTimer(audio_bytes=len(audio[0]) if audio else 0)
        try:
            if audio is not None:
                await self.send({"type": "status", "turn": turn, "stage": "transcribing"})
                with timer.stage("asr_ms"):
                    question = await self.transcribe(*audio)
                await self.send({"type": "transcript", "turn": turn, "text": question})

            stage = "thinking"
            await self.send({"type": "status", "turn": turn, "stage": "thinking"})
            assert question is not None
            with timer.stage("tutor_ms"):  # textbook search + language model
                answer = await self.ask_tutor(question, spoken=audio is not None)
            timer.mark("answer_ms")
            self.history += [
                ConversationTurn("user", question.strip()),
                ConversationTurn("assistant", answer.answer),
            ]
            self.history = self.history[-MAX_SESSION_HISTORY:]

            tts = self.voice() if self.speak_answers else None
            segments = tts.segments(answer.answer) if tts else []
            await self.send(
                {
                    "type": "answer",
                    "turn": turn,
                    "answer": answer.answer,
                    "truncated": answer.truncated,
                    "grounded": answer.grounded,
                    "sources": [
                        {"textbook": s.textbook, "chapter": s.chapter, "page": s.page}
                        for s in answer.sources
                    ],
                    "segments": len(segments),
                    "language": self.language,
                    "mode": self.mode,
                }
            )
            await self.save_exchange(turn, question, audio is not None, answer)
            if tts and segments:
                stage = "speaking"
                await self.send({"type": "status", "turn": turn, "stage": "speaking"})
                await self.speak(turn, tts, segments, timer)
            timer.mark("total_ms")
            timings = timer.result()
            # Numbers only, never the question or answer (privacy).
            logger.info(
                "session %s turn %d timings %s",
                self.session_id,
                turn,
                " ".join(f"{k}={v}" for k, v in timings.items()),
            )
            await self.send({"type": "done", "turn": turn, "timings": timings})
        except asyncio.CancelledError:
            raise
        except TurnError as exc:
            extra = {"retry_after": round(exc.retry_after)} if exc.retry_after else {}
            await self.send_error(exc.code, turn, stage=stage, **extra)
        except Exception:
            logger.exception("session %s turn failed", self.session_id)
            await self.send_error("server", turn, stage=stage)

    def voice(self) -> TextToSpeechService | None:
        """The voice for the current language (MyanmarTTS or Piper)."""
        if self.language == "en":
            return getattr(self.state, "tts_en", None)
        return self.state.tts

    async def transcribe(self, data: bytes, fmt: AudioFormat) -> str:
        stt: SpeechToTextService | None = (
            getattr(self.state, "stt_en", None) if self.language == "en" else self.state.stt
        )
        if stt is None:
            raise TurnError("asr_unavailable")
        try:
            result = await run_in_threadpool(stt.transcribe, data, fmt)
        except AudioError as exc:
            raise TurnError(exc.code) from exc
        except Exception as exc:
            logger.exception("transcription failed")
            raise TurnError("transcription_failed") from exc
        return result.text

    async def ask_tutor(self, question: str, *, spoken: bool):
        tutor: AITutorService | None = self.state.tutor
        if tutor is None:
            raise TurnError("llm_unavailable")
        try:
            return await tutor.generate_answer(
                question,
                self.grade,
                self.subject,
                self.history,
                spoken=spoken,
                language=self.language,
                mode=self.mode,
            )
        except TutorInputError as exc:
            raise TurnError(exc.code) from exc
        except LLMRateLimitedError as exc:
            raise TurnError(exc.code, exc.retry_after_seconds or 60) from exc
        except LLMError as exc:
            raise TurnError(exc.code) from exc

    async def speak(
        self,
        turn: int,
        tts: TextToSpeechService,
        segments: list[str],
        timer: "TurnTimer | None" = None,
    ) -> None:
        """Synthesize segment by segment and send each as soon as it is ready, so the
        browser can start playing the first sentence while the rest are generated."""
        total = len(segments)
        for index, segment in enumerate(segments):
            try:
                if timer is not None:
                    with timer.stage("tts_ms"):
                        result = await run_in_threadpool(tts.synthesize, segment)
                else:
                    result = await run_in_threadpool(tts.synthesize, segment)
            except NothingToSayError:
                continue
            except Exception:
                logger.exception("synthesis failed")
                await self.send(
                    {
                        "type": "audio_error",
                        "turn": turn,
                        "index": index,
                        "code": "synthesis_failed",
                    }
                )
                return
            await self.send(
                {
                    "type": "audio",
                    "turn": turn,
                    "index": index,
                    "total": total,
                    "duration": result.duration_seconds,
                },
                binary=result.audio,
            )
            if timer is not None:
                timer.mark("first_audio_ms", once=True)
                timer.add("audio_seconds", result.duration_seconds)


@router.websocket(PATH)
async def learning_session(ws: WebSocket) -> None:
    settings = get_settings()
    # Browsers do not apply CORS to WebSockets: check the Origin ourselves, so another
    # website cannot open a session (and spend our quota) from a student's browser.
    if not origin_allowed(
        ws.headers.get("origin"),
        ws.headers.get("host"),
        allowed=settings.cors_origins,
        allow_same_origin=settings.allow_same_origin,
    ):
        await ws.close(code=1008, reason="origin not allowed")
        return
    await ws.accept()
    # Signed in? The login cookie comes with the WebSocket handshake (same site).
    account = None
    auth = getattr(ws.app.state, "auth", None)
    if auth is not None:
        token = ws.cookies.get(ws.app.state.auth_policy.cookie_name)
        try:
            account = await run_in_threadpool(auth.account_for_token, token)
        except Exception:
            logger.exception("could not check the login; continuing as a guest")
    await LearningSession(ws, settings, account).run()
