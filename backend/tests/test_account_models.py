"""Phase 7 schema: accounts, profiles, login sessions, conversations, messages, study sessions.

Runs against a database built by the real Alembic migrations (not create_all), so the
constraints and defaults tested here are the ones that ship.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.seed import get_subject
from app.models import (
    AuthSession,
    Conversation,
    LearningSession,
    Message,
    StudentProfile,
    User,
)
from tests.db_utils import migrated_engine, seeded_sessionmaker

USER_TABLES = (StudentProfile, AuthSession, Conversation, Message, LearningSession)


@pytest.fixture
def engine(tmp_path) -> Engine:
    return migrated_engine(tmp_path)


@pytest.fixture
def session(engine) -> Session:
    with seeded_sessionmaker(engine)() as session:
        yield session


def make_student(session: Session, username: str = "aung") -> User:
    biology = get_subject(session, 12, "biology")
    user = User(username=username, password_hash="argon2-hash-placeholder")
    user.profile = StudentProfile(grade_id=biology.grade_id, default_subject_id=biology.id)
    session.add(user)
    session.flush()
    session.add(
        AuthSession(
            user_id=user.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
    )
    conversation = Conversation(user_id=user.id, subject_id=biology.id, title="photosynthesis")
    conversation.messages = [
        Message(position=0, role="user", content="question", spoken=True),
        Message(
            position=1,
            role="assistant",
            content="answer",
            grounded=True,
            sources=[{"textbook": "Biology", "chapter": "Chapter 2", "page": 3}],
        ),
    ]
    session.add(conversation)
    session.add(
        LearningSession(
            user_id=user.id, grade_id=biology.grade_id, subject_id=biology.id, questions_asked=1
        )
    )
    session.commit()
    return user


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_student_data_round_trips(session):
    user = make_student(session)
    session.expire_all()
    loaded = session.get(User, user.id)
    assert loaded.role == "student"
    assert loaded.profile.speak_answers and loaded.profile.sound_cues
    assert loaded.profile.save_history
    assert loaded.profile.preferred_language == "my"
    assert loaded.profile.default_subject.code == "biology"
    conversation = session.scalars(select(Conversation)).one()
    assert [m.role for m in conversation.messages] == ["user", "assistant"]
    assert conversation.messages[0].spoken is True
    assert conversation.messages[1].sources == [
        {"textbook": "Biology", "chapter": "Chapter 2", "page": 3}
    ]


def test_deleting_a_user_deletes_all_their_data_but_not_other_students(session):
    aung = make_student(session, "aung")
    make_student(session, "su")
    assert all(count(session, model) == 2 for model in (User, StudentProfile, AuthSession))
    assert count(session, Message) == 4

    # Database-level cascade (what Supabase will also do), not just the ORM.
    session.execute(text("DELETE FROM users WHERE id = :id"), {"id": aung.id.hex})
    session.commit()
    session.expire_all()

    assert count(session, User) == 1
    for model in USER_TABLES:
        remaining = session.scalars(select(model)).all()
        assert remaining, model.__tablename__
        owner = "conversation" if model is Message else "user"
        for row in remaining:
            user = row.conversation.user if owner == "conversation" else row.user
            assert user.username == "su", model.__tablename__


def test_usernames_are_unique(session):
    make_student(session, "aung")
    session.add(User(username="aung", password_hash="x"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_one_profile_per_user(session):
    user = make_student(session)
    session.add(StudentProfile(user_id=user.id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_message_role_is_restricted(session):
    make_student(session)
    conversation = session.scalars(select(Conversation)).one()
    session.add(Message(conversation_id=conversation.id, position=2, role="system", content="x"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_message_positions_are_unique_within_a_conversation(session):
    make_student(session)
    conversation = session.scalars(select(Conversation)).one()
    session.add(Message(conversation_id=conversation.id, position=1, role="user", content="x"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_session_tokens_are_unique(session):
    user = make_student(session)
    existing = session.scalars(select(AuthSession)).one()
    session.add(
        AuthSession(user_id=user.id, token_hash=existing.token_hash, expires_at=existing.expires_at)
    )
    with pytest.raises(IntegrityError):
        session.commit()


def test_migration_server_defaults(engine):
    """Rows inserted without the ORM (e.g. by SQL on Supabase) get the same defaults."""
    user_id = uuid.uuid4().hex
    now = datetime.now(UTC).isoformat()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, password_hash, created_at) "
                "VALUES (:id, 'raw', 'x', :now)"
            ),
            {"id": user_id, "now": now},
        )
        connection.execute(
            text(
                "INSERT INTO student_profiles (id, user_id, created_at, updated_at) "
                "VALUES (:id, :user_id, :now, :now)"
            ),
            {"id": uuid.uuid4().hex, "user_id": user_id, "now": now},
        )
        role = connection.scalar(text("SELECT role FROM users"))
        prefs = connection.execute(
            text(
                "SELECT preferred_language, speak_answers, sound_cues, save_history "
                "FROM student_profiles"
            )
        ).one()
    assert role == "student"
    assert tuple(prefs) == ("my", 1, 1, 1)


def test_deleting_a_subject_keeps_history(session):
    """History must survive curriculum changes: subject links become empty, rows stay."""
    make_student(session)
    chemistry = get_subject(session, 12, "chemistry")
    conversation = session.scalars(select(Conversation)).one()
    conversation.subject_id = chemistry.id
    session.commit()

    session.execute(text("DELETE FROM subjects WHERE id = :id"), {"id": chemistry.id.hex})
    session.commit()
    session.expire_all()
    assert session.scalars(select(Conversation)).one().subject_id is None
