"""WebSocket learning session: the whole voice loop over one connection (plan Phase 5).

    student audio --> speech-to-text --> AI tutor --> text-to-speech --> audio segments

Protocol (JSON text frames; audio as binary frames):

Client -> server
    {"type": "start", "grade": 12, "subject": "biology", "history": [...]}
        Must come first. `history` (optional) restores a conversation after a reconnect:
        the browser keeps it in sessionStorage.
        `speak` (optional, default true): false = text answers only, no speech synthesis
        (e.g. the student prefers their own screen reader voice).
    {"type": "set_subject", "subject": "physics"}
    {"type": "set_speak", "speak": false}
    {"type": "ask_text", "question": "...", "turn": 7}
    {"type": "ask_audio", "mime": "audio/webm", "turn": 8}   then ONE binary frame (recording)
        `turn` is chosen by the client (increasing); every reply about that question carries
        it, so the client can ignore messages from a turn it has abandoned.
    {"type": "cancel"}       stop the current turn (e.g. student starts a new recording)
    {"type": "reset"}        new conversation: cancel and forget the history
    {"type": "ping"}

Server -> client (every turn message carries "turn", so the client can drop stale ones)
    {"type": "ready", "session_id", "asr", "tts", "tutor"}
    {"type": "status", "turn", "stage": "transcribing" | "thinking" | "speaking"}
    {"type": "transcript", "turn", "text"}
    {"type": "answer", "turn", "answer", "truncated", "grounded", "segments"}
    {"type": "audio", "turn", "index", "total", "duration"}   followed by ONE binary WAV frame
    {"type": "audio_error", "turn", "index", "code"}   speech failed; the text answer stands
    {"type": "done", "turn"}
    {"type": "cancelled", "turn"}
    {"type": "error", "turn", "code", "retry_after"?}
    {"type": "pong"}

A new question while a turn is running cancels that turn (interrupt). The server keeps the
history only for the life of the connection; nothing is stored. Audio, questions and answers
are never logged.
"""

import asyncio
import json
import logging
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from app.api.conversation import consume_tutor_quota
from app.core.config import Settings, get_settings
from app.core.curriculum import SUPPORTED_GRADES, SubjectId
from app.core.rate_limit import client_key
from app.schemas.conversation import MAX_HISTORY_ITEMS, MAX_MESSAGE_CHARS, HistoryMessage
from app.services.ai_tutor import AITutorService, ConversationTurn, TutorInputError
from app.services.audio_processor import AudioError
from app.services.llm.base import LLMError, LLMRateLimitedError
from app.services.speech_to_text import SpeechToTextService
from app.services.text_to_speech import NothingToSayError, TextToSpeechService
from app.utils.audio import AudioFormat, format_for_content_type, sniff_format
from app.utils.speech_text import speech_segments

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
    | AskTextMessage
    | AskAudioMessage
    | SimpleMessage,
    Field(discriminator="type"),
]
_parse_message = TypeAdapter(ClientMessage).validate_python


class TurnError(Exception):
    def __init__(self, code: str, retry_after: float | None = None):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


# --- Session --------------------------------------------------------------------------------


class LearningSession:
    def __init__(self, ws: WebSocket, settings: Settings):
        self.ws = ws
        self.settings = settings
        self.state = ws.app.state
        self.session_id = uuid.uuid4().hex[:12]
        self.client = client_key(ws)
        self.started = False
        self.grade = SUPPORTED_GRADES[0]
        self.subject: SubjectId = "myanmar"
        self.history: list[ConversationTurn] = []
        self.speak_answers = True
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
            logger.info("session %s closed after %d turns", self.session_id, self.turn)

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
        elif isinstance(message, SetSubjectMessage):
            self.subject = message.subject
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
            await self.send({"type": "reset"})

    async def on_start(self, message: StartMessage) -> None:
        if message.grade not in SUPPORTED_GRADES:
            await self.send_error("unsupported_grade")
            return
        self.grade = message.grade
        self.subject = message.subject
        self.speak_answers = message.speak
        self.history = [
            ConversationTurn(m.role, m.content) for m in message.history if m.content.strip()
        ][-MAX_SESSION_HISTORY:]
        self.started = True
        await self.send(
            {
                "type": "ready",
                "session_id": self.session_id,
                "asr": self.state.stt is not None,
                "tts": self.state.tts is not None,
                "tutor": self.state.tutor is not None,
                "max_audio_bytes": self.settings.max_upload_bytes,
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
        try:
            if audio is not None:
                await self.send({"type": "status", "turn": turn, "stage": "transcribing"})
                question = await self.transcribe(*audio)
                await self.send({"type": "transcript", "turn": turn, "text": question})

            stage = "thinking"
            await self.send({"type": "status", "turn": turn, "stage": "thinking"})
            assert question is not None
            answer = await self.ask_tutor(question, spoken=audio is not None)
            self.history += [
                ConversationTurn("user", question.strip()),
                ConversationTurn("assistant", answer.answer),
            ]
            self.history = self.history[-MAX_SESSION_HISTORY:]

            tts: TextToSpeechService | None = self.state.tts if self.speak_answers else None
            segments = speech_segments(answer.answer) if tts else []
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
                }
            )
            if tts and segments:
                stage = "speaking"
                await self.send({"type": "status", "turn": turn, "stage": "speaking"})
                await self.speak(turn, tts, segments)
            await self.send({"type": "done", "turn": turn})
        except asyncio.CancelledError:
            raise
        except TurnError as exc:
            extra = {"retry_after": round(exc.retry_after)} if exc.retry_after else {}
            await self.send_error(exc.code, turn, stage=stage, **extra)
        except Exception:
            logger.exception("session %s turn failed", self.session_id)
            await self.send_error("server", turn, stage=stage)

    async def transcribe(self, data: bytes, fmt: AudioFormat) -> str:
        stt: SpeechToTextService | None = self.state.stt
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
                question, self.grade, self.subject, self.history, spoken=spoken
            )
        except TutorInputError as exc:
            raise TurnError(exc.code) from exc
        except LLMRateLimitedError as exc:
            raise TurnError(exc.code, exc.retry_after_seconds or 60) from exc
        except LLMError as exc:
            raise TurnError(exc.code) from exc

    async def speak(self, turn: int, tts: TextToSpeechService, segments: list[str]) -> None:
        """Synthesize segment by segment and send each as soon as it is ready, so the
        browser can start playing the first sentence while the rest are generated."""
        total = len(segments)
        for index, segment in enumerate(segments):
            try:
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


@router.websocket(PATH)
async def learning_session(ws: WebSocket) -> None:
    settings = get_settings()
    # Browsers do not apply CORS to WebSockets: check the Origin ourselves, so another
    # website cannot open a session (and spend our quota) from a student's browser.
    origin = ws.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins:
        await ws.close(code=1008, reason="origin not allowed")
        return
    await ws.accept()
    await LearningSession(ws, settings).run()
