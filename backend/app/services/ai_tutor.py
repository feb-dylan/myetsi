"""AITutorService: Burmese question (+ grade, subject, history) -> Burmese answer.

The rest of the app talks only to this service. It hides the concrete language model
(`LanguageModel`), so the model or provider can be swapped by configuration.

Conversation history lives in the student's browser and is sent with every question
(decided with the user), so the server stores nothing. Because it comes from the client,
it is treated as untrusted input: only user/assistant roles, length-capped, trimmed to the
most recent turns.

Privacy: questions, history and answers are student data and are never logged.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from fastapi.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.curriculum import SUBJECTS, SUPPORTED_GRADES, Language, Mode, SubjectId
from app.services.llm.base import (
    ChatMessage,
    LanguageModel,
    LLMResponseError,
    LLMUnavailableError,
)
from app.services.tutor_prompts import PROMPT_VERSION, build_system_prompt

if TYPE_CHECKING:
    from app.services.textbook_retrieval import Passage, TextbookRetrievalService

logger = logging.getLogger(__name__)

SENTENCE_END = "။"
_TO_MY_DIGITS = str.maketrans("0123456789", "၀၁၂၃၄၅၆၇၈၉")
_FROM_MY_DIGITS = str.maketrans("၀၁၂၃၄၅၆၇၈၉", "0123456789")
_SOURCES_LINE = re.compile(r"^\s*SOURCES?\s*:\s*(.*?)\s*$", re.IGNORECASE | re.MULTILINE)
#: Follow-ups shorter than this are searched together with the previous question
#: (a question like "why is that important" says nothing about the topic on its own).
SHORT_FOLLOW_UP_CHARS = 60


class TutorInputError(ValueError):
    """Invalid question, grade, subject or history. `code` is the API error code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ConversationTurn:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class TutorAnswer:
    answer: str
    model: str
    latency_ms: int
    truncated: bool
    """True when the model hit the length limit and the answer was cut short."""
    grounded: bool
    """True only when the model used retrieved textbook passages."""
    prompt_version: str
    sources: list["SourceRef"] = field(default_factory=list)
    """The textbook passages the answer used (from the database, never from the model)."""


@dataclass(frozen=True)
class SourceRef:
    textbook: str
    chapter: str | None
    page: int | None


# --- Text helpers -------------------------------------------------------------------------

_MD_HEADING = re.compile(r"^\s*#{1,6}\s*", re.MULTILINE)
_MD_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.MULTILINE)
_MD_EMPHASIS = re.compile(r"\*\*|__|`+")
_MD_STAR = re.compile(r"(?<![\w*])\*(?=\S)|(?<=\S)\*(?![\w*])")
_EXTRA_BLANK_LINES = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip()


def to_spoken_text(text: str) -> str:
    """Remove Markdown the prompt forbids but models sometimes emit anyway.

    A screen reader (and later TTS) would read "star star" or "hash" aloud. Numbered list
    markers are removed too; the prompt asks for spoken ordinals (ပထမ, ဒုတိယ) instead.
    """
    text = _MD_HEADING.sub("", text)
    text = _MD_BULLET.sub("", text)
    text = _MD_EMPHASIS.sub("", text)
    text = _MD_STAR.sub("", text)
    text = _EXTRA_BLANK_LINES.sub("\n\n", text)
    return text.strip()


def trim_to_last_sentence(text: str) -> str:
    """For a cut-off answer: drop the unfinished last sentence, if a full one exists."""
    cut = max(text.rfind(SENTENCE_END), text.rfind(". "), text.rfind("?"))
    if cut <= 0:
        return text
    return text[: cut + 1].rstrip()


def parse_sources(text: str, count: int) -> tuple[str, list[int] | None]:
    """Remove the model's final "SOURCES: 1, 3" line.

    Returns (answer without the line, 0-based passage indexes used). None means the model
    gave no SOURCES line, which is treated as "not grounded" (conservative).
    """
    matches = list(_SOURCES_LINE.finditer(text))
    if not matches:
        return text, None
    last = matches[-1]
    used: list[int] = []
    for token in re.findall(r"[0-9၀-၉]+", last.group(1)):
        n = int(token.translate(_FROM_MY_DIGITS))
        if 1 <= n <= count and n - 1 not in used:
            used.append(n - 1)
    return (text[: last.start()] + text[last.end() :]).strip(), used


def _my_number(n: int) -> str:
    return str(n).translate(_TO_MY_DIGITS)


def citation_sentence(sources: list[SourceRef]) -> str:
    """Spoken Burmese reference built only from database metadata (never invented)."""
    by_book: dict[tuple[str, str | None], list[int]] = {}
    for s in sources:
        pages = by_book.setdefault((s.textbook, s.chapter), [])
        if s.page is not None and s.page not in pages:
            pages.append(s.page)
    parts = []
    for (title, chapter), pages in by_book.items():
        where = title + (f"၊ {chapter}" if chapter else "")
        if pages:
            numbers = " နှင့် ".join(_my_number(p) for p in sorted(pages))
            where += f"၊ စာမျက်နှာ {numbers}"
        parts.append(where)
    return "ဤအဖြေသည် " + "၊ ".join(parts) + " ကို အခြေခံထားပါသည်။"


NOT_IN_TEXTBOOK = "ဤအဖြေကို ဖတ်စာအုပ်ထဲတွင် ရှာမတွေ့သဖြင့် ဖတ်စာအုပ်နှင့် တိုက်စစ်ထားခြင်း မရှိပါ။"

NOT_IN_TEXTBOOK_EN = (
    "I did not find this in the textbook, so this answer is not checked against the textbook."
)


def citation_sentence_en(sources: list[SourceRef]) -> str:
    """Spoken English reference built only from database metadata (never invented)."""
    by_book: dict[tuple[str, str | None], list[int]] = {}
    for s in sources:
        pages = by_book.setdefault((s.textbook, s.chapter), [])
        if s.page is not None and s.page not in pages:
            pages.append(s.page)
    parts = []
    for (title, chapter), pages in by_book.items():
        where = title + (f", {chapter}" if chapter else "")
        if pages:
            numbers = sorted(pages)
            label = "page" if len(numbers) == 1 else "pages"
            where += f", {label} " + " and ".join(str(p) for p in numbers)
        parts.append(where)
    return "This answer is based on " + "; ".join(parts) + "."


# --- Service ------------------------------------------------------------------------------


class AITutorService:
    def __init__(
        self,
        model: LanguageModel,
        settings: Settings,
        retrieval: "TextbookRetrievalService | None" = None,
    ):
        self.model = model
        self.settings = settings
        self.retrieval = retrieval

    async def _retrieve(
        self,
        question: str,
        grade: int,
        subject: str,
        history: list[ConversationTurn],
        language: Language = "my",
    ) -> tuple[list["Passage"], bool]:
        """(passages, subject has textbooks in this language). Never fails the answer: a
        search error means no passages, and the answer is then marked as not checked."""
        if self.retrieval is None or not self.settings.rag_enabled:
            return [], False
        query = question
        if len(question) < SHORT_FOLLOW_UP_CHARS:
            previous = next((t.content for t in reversed(history) if t.role == "user"), "")
            query = f"{previous} {question}".strip()
        try:
            if not self.retrieval.has_textbooks(grade, subject, language):
                return [], False
            passages = await run_in_threadpool(
                self.retrieval.retrieve_relevant_content, query, grade, subject, None, language
            )
        except Exception:
            logger.exception("textbook retrieval failed")
            return [], True
        return passages, True

    def _validate_question(self, question: str) -> str:
        question = normalize_text(question)
        if not question:
            raise TutorInputError("empty_question", "The question is empty.")
        if len(question) > self.settings.tutor_max_question_chars:
            raise TutorInputError(
                "question_too_long",
                f"The question is longer than {self.settings.tutor_max_question_chars} characters.",
            )
        return question

    @staticmethod
    def _validate_course(grade: int, subject: str) -> SubjectId:
        if grade not in SUPPORTED_GRADES:
            raise TutorInputError("unsupported_grade", f"Grade {grade} is not supported yet.")
        if subject not in SUBJECTS:
            raise TutorInputError("unsupported_subject", f"Unknown subject: {subject!r}.")
        return subject  # type: ignore[return-value]

    def _prepare_history(self, history: list[ConversationTurn]) -> list[ChatMessage]:
        """Keep the most recent turns that fit the message and character budgets.

        Oldest turns are dropped first. The kept history always starts with a student turn,
        so the model never sees an answer without its question.
        """
        cap = self.settings.tutor_max_message_chars
        cleaned = [
            ChatMessage(turn.role, normalize_text(turn.content)[:cap])
            for turn in history
            if turn.role in ("user", "assistant") and turn.content.strip()
        ]
        kept: list[ChatMessage] = []
        budget = self.settings.tutor_max_history_chars
        for message in reversed(cleaned[-self.settings.tutor_max_history_messages :]):
            if len(message.content) > budget:
                break
            budget -= len(message.content)
            kept.append(message)
        kept.reverse()
        while kept and kept[0].role != "user":
            kept.pop(0)
        return kept

    async def generate_answer(
        self,
        question: str,
        grade: int,
        subject: str,
        conversation_history: list[ConversationTurn] | None = None,
        *,
        spoken: bool = False,
        language: Language = "my",
        mode: Mode = "book",
    ) -> TutorAnswer:
        """Raises TutorInputError for bad input and LLMError subclasses for model failures.

        `spoken`: the question came from speech recognition and may contain recognition
        errors; the tutor then recovers the intended question and restates it.
        `language`: "my" Burmese (default) or "en" English, for the answer, the textbook
        searched and the citation. `mode`: "book" searches the textbook (default), "free"
        answers general-knowledge questions without it.
        """
        subject_id = self._validate_course(grade, subject)
        question = self._validate_question(question)
        history = conversation_history or []
        passages: list[Passage] = []
        has_textbooks = False
        if mode == "book":
            passages, has_textbooks = await self._retrieve(
                question, grade, subject_id, history, language
            )

        system = build_system_prompt(
            grade, subject_id, spoken=spoken, passages=passages, language=language, mode=mode
        )
        messages = [
            ChatMessage("system", system),
            *self._prepare_history(history),
            ChatMessage("user", question),
        ]
        completion = await self.model.complete(
            messages,
            max_tokens=self.settings.llm_max_tokens,
            temperature=self.settings.llm_temperature,
        )

        text, used = parse_sources(completion.text, len(passages))
        answer = to_spoken_text(text)
        truncated = completion.finish_reason == "length"
        if truncated:
            answer = trim_to_last_sentence(answer)
        if not answer:
            # Only formatting symbols came back: nothing a student could listen to.
            raise LLMResponseError("The language model returned an empty answer.")

        sources = [
            SourceRef(passages[i].textbook_title, passages[i].chapter, passages[i].page_number)
            for i in (used or [])
        ]
        grounded = bool(sources)
        # Honesty rules: cite real sources, and say when a textbook exists but did not help.
        english = language == "en"
        if grounded:
            cite = citation_sentence_en(sources) if english else citation_sentence(sources)
            answer = f"{answer}\n\n{cite}"
        elif has_textbooks:
            answer = f"{answer}\n\n{NOT_IN_TEXTBOOK_EN if english else NOT_IN_TEXTBOOK}"

        # Metadata only: the question and answer are student data and are not logged.
        logger.info(
            "tutor answered: grade=%d subject=%s lang=%s mode=%s history=%d passages=%d "
            "used=%d latency=%dms truncated=%s",
            grade,
            subject_id,
            language,
            mode,
            len(messages) - 2,
            len(passages),
            len(sources),
            completion.latency_ms,
            truncated,
        )
        return TutorAnswer(
            answer=answer,
            model=completion.model,
            latency_ms=completion.latency_ms,
            truncated=truncated,
            grounded=grounded,
            prompt_version=PROMPT_VERSION,
            sources=sources,
        )

    async def aclose(self) -> None:
        await self.model.aclose()


_LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


def build_language_model(settings: Settings) -> LanguageModel:
    """Create the configured model client. Raises LLMUnavailableError if misconfigured."""
    if settings.llm_provider != "openai_compatible":
        raise LLMUnavailableError(f"Unknown LLM provider: {settings.llm_provider!r}.")

    api_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    is_local = any(f"//{host}" in settings.llm_base_url for host in _LOCAL_HOSTS)
    if not api_key and not is_local:
        raise LLMUnavailableError("LLM_API_KEY is not set in backend/.env.")

    from app.services.llm.openai_compatible import OpenAICompatibleModel

    return OpenAICompatibleModel(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        api_key=api_key,
        timeout_seconds=settings.llm_timeout_seconds,
        extra_body=settings.llm_extra_body,
    )
