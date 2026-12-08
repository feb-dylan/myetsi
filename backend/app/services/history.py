"""Learning history (Phase 7 Task 4): saved conversations and study sessions.

Only signed-in students with "Save my history" on are recorded, and only text: the question
(typed, or the speech-recognition transcript) and the tutor's answer with its citations.
Recordings are never stored. Every query is scoped to the signed-in user's id, so another
student's conversation id behaves exactly like one that does not exist.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.core.curriculum import SUBJECTS
from app.models import (
    Conversation,
    Grade,
    LearningSession,
    Message,
    QuizAttempt,
    StudentProfile,
    StudyProgress,
    Subject,
)
from app.models.base import utcnow
from app.services.accounts import as_utc

TITLE_MAX = 80
MAX_LIST = 100


def make_title(question: str) -> str:
    """The first words of the first question, on one line."""
    text = " ".join(question.split())
    return text if len(text) <= TITLE_MAX else text[: TITLE_MAX - 1].rstrip() + "…"


@dataclass(frozen=True)
class ConversationSummary:
    id: uuid.UUID
    title: str
    subject: str | None
    created_at: datetime
    updated_at: datetime
    question_count: int


@dataclass(frozen=True)
class SavedMessage:
    id: uuid.UUID
    role: str
    content: str
    spoken: bool
    grounded: bool | None
    sources: list[dict[str, Any]]
    created_at: datetime


@dataclass(frozen=True)
class ConversationDetail:
    summary: ConversationSummary
    messages: list[SavedMessage] = field(default_factory=list)


@dataclass(frozen=True)
class StudySession:
    id: uuid.UUID
    grade: int | None
    subject: str | None
    started_at: datetime
    ended_at: datetime | None
    questions_asked: int


class HistoryService:
    def __init__(self, sessions: sessionmaker[Session], *, clock: Callable[[], datetime] = utcnow):
        self._sessions = sessions
        self._clock = clock

    # --- helpers ---

    @staticmethod
    def _subject_id(session: Session, grade: int, code: str | None) -> uuid.UUID | None:
        if code is None or code not in SUBJECTS:
            return None
        return session.scalar(
            select(Subject.id).join(Grade).where(Grade.level == grade, Subject.code == code)
        )

    @staticmethod
    def _owned(session: Session, user_id: uuid.UUID, conversation_id: uuid.UUID):
        return session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )

    @staticmethod
    def _summary(conversation: Conversation, question_count: int) -> ConversationSummary:
        return ConversationSummary(
            id=conversation.id,
            title=conversation.title,
            subject=conversation.subject.code if conversation.subject else None,
            created_at=as_utc(conversation.created_at),
            updated_at=as_utc(conversation.updated_at),
            question_count=question_count,
        )

    # --- settings ---

    def saving_enabled(self, user_id: uuid.UUID) -> bool:
        with self._sessions() as session:
            enabled = session.scalar(
                select(StudentProfile.save_history).where(StudentProfile.user_id == user_id)
            )
            return bool(enabled)

    def owns(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> bool:
        with self._sessions() as session:
            return self._owned(session, user_id, conversation_id) is not None

    # --- recording ---

    def record_exchange(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID | None,
        *,
        grade: int,
        subject: str,
        question: str,
        spoken: bool,
        answer: str,
        grounded: bool,
        sources: Sequence[dict[str, Any]],
    ) -> uuid.UUID | None:
        """Save one question and its answer. Appends to `conversation_id` when it is this
        student's, otherwise starts a new conversation. Returns the conversation id, or None
        when the student turned saving off."""
        question = question.strip()
        if not question or not answer:
            return None
        with self._sessions() as session:
            enabled = session.scalar(
                select(StudentProfile.save_history).where(StudentProfile.user_id == user_id)
            )
            if not enabled:
                return None
            now = self._clock()
            conversation = (
                self._owned(session, user_id, conversation_id) if conversation_id else None
            )
            if conversation is None:
                conversation = Conversation(
                    user_id=user_id,
                    subject_id=self._subject_id(session, grade, subject),
                    title=make_title(question),
                    created_at=now,
                    updated_at=now,
                )
                session.add(conversation)
                session.flush()
                position = 0
            else:
                position = (
                    session.scalar(
                        select(func.max(Message.position)).where(
                            Message.conversation_id == conversation.id
                        )
                    )
                    or 0
                ) + 1
                conversation.updated_at = now
            session.add_all(
                [
                    Message(
                        conversation_id=conversation.id,
                        position=position,
                        role="user",
                        content=question,
                        spoken=spoken,
                        created_at=now,
                    ),
                    Message(
                        conversation_id=conversation.id,
                        position=position + 1,
                        role="assistant",
                        content=answer,
                        grounded=grounded,
                        sources=[dict(s) for s in sources],
                        created_at=now,
                    ),
                ]
            )
            session.commit()
            return conversation.id

    # --- conversations ---

    def list_conversations(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[ConversationSummary], int]:
        limit = max(1, min(limit, MAX_LIST))
        with self._sessions() as session:
            total = session.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.user_id == user_id)
            )
            questions = (
                select(func.count())
                .where(Message.conversation_id == Conversation.id, Message.role == "user")
                .correlate(Conversation)
                .scalar_subquery()
            )
            rows = session.execute(
                select(Conversation, questions)
                .options(selectinload(Conversation.subject))
                .where(Conversation.user_id == user_id)
                .order_by(Conversation.updated_at.desc(), Conversation.id)
                .limit(limit)
                .offset(max(0, offset))
            ).all()
            return [self._summary(c, n) for c, n in rows], int(total or 0)

    def get_conversation(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> ConversationDetail | None:
        with self._sessions() as session:
            conversation = self._owned(session, user_id, conversation_id)
            if conversation is None:
                return None
            messages = [
                SavedMessage(
                    id=m.id,
                    role=m.role,
                    content=m.content,
                    spoken=m.spoken,
                    grounded=m.grounded,
                    sources=list(m.sources or []),
                    created_at=as_utc(m.created_at),
                )
                for m in conversation.messages
            ]
            questions = sum(1 for m in messages if m.role == "user")
            return ConversationDetail(self._summary(conversation, questions), messages)

    def create_conversation(
        self, user_id: uuid.UUID, *, grade: int, subject: str | None, title: str | None
    ) -> ConversationSummary:
        now = self._clock()
        with self._sessions() as session:
            conversation = Conversation(
                user_id=user_id,
                subject_id=self._subject_id(session, grade, subject),
                title=make_title(title or "") or "-",
                created_at=now,
                updated_at=now,
            )
            session.add(conversation)
            session.commit()
            session.refresh(conversation, ["subject"])
            return self._summary(conversation, 0)

    def delete_conversation(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> bool:
        with self._sessions() as session:
            result = session.execute(
                delete(Conversation).where(
                    Conversation.id == conversation_id, Conversation.user_id == user_id
                )
            )
            session.commit()
            return result.rowcount > 0

    def delete_all(self, user_id: uuid.UUID) -> None:
        """Delete every saved conversation, study session, quiz attempt and progress row."""
        with self._sessions() as session:
            session.execute(delete(Conversation).where(Conversation.user_id == user_id))
            session.execute(delete(LearningSession).where(LearningSession.user_id == user_id))
            session.execute(delete(QuizAttempt).where(QuizAttempt.user_id == user_id))
            session.execute(delete(StudyProgress).where(StudyProgress.user_id == user_id))
            session.commit()

    # --- study sessions ---

    def start_study_session(self, user_id: uuid.UUID, grade: int, subject: str) -> uuid.UUID | None:
        """Start recording a study period, or None when saving is off."""
        with self._sessions() as session:
            enabled = session.scalar(
                select(StudentProfile.save_history).where(StudentProfile.user_id == user_id)
            )
            if not enabled:
                return None
            study = LearningSession(
                user_id=user_id,
                grade_id=session.scalar(select(Grade.id).where(Grade.level == grade)),
                subject_id=self._subject_id(session, grade, subject),
                started_at=self._clock(),
            )
            session.add(study)
            session.commit()
            return study.id

    def count_question(self, user_id: uuid.UUID, study_id: uuid.UUID) -> None:
        with self._sessions() as session:
            session.execute(
                update(LearningSession)
                .where(LearningSession.id == study_id, LearningSession.user_id == user_id)
                .values(questions_asked=LearningSession.questions_asked + 1)
            )
            session.commit()

    def end_study_session(self, user_id: uuid.UUID, study_id: uuid.UUID) -> None:
        with self._sessions() as session:
            session.execute(
                update(LearningSession)
                .where(
                    LearningSession.id == study_id,
                    LearningSession.user_id == user_id,
                    LearningSession.ended_at.is_(None),
                )
                .values(ended_at=self._clock())
            )
            session.commit()

    def list_study_sessions(self, user_id: uuid.UUID, *, limit: int = 50) -> list[StudySession]:
        limit = max(1, min(limit, MAX_LIST))
        with self._sessions() as session:
            rows = session.scalars(
                select(LearningSession)
                .options(selectinload(LearningSession.grade), selectinload(LearningSession.subject))
                .where(LearningSession.user_id == user_id)
                .order_by(LearningSession.started_at.desc())
                .limit(limit)
            ).all()
            return [
                StudySession(
                    id=s.id,
                    grade=s.grade.level if s.grade else None,
                    subject=s.subject.code if s.subject else None,
                    started_at=as_utc(s.started_at),
                    ended_at=as_utc(s.ended_at) if s.ended_at else None,
                    questions_asked=s.questions_asked,
                )
                for s in rows
            ]
