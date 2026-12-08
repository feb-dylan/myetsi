"""Shared setup for Phase 7 tests: a migrated database with the account services installed
on the app, plus helpers to create signed-in students."""

from dataclasses import dataclass

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.auth import AuthPolicy
from app.api.conversation import TutorLimits
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import Passwords
from app.main import app
from app.services.accounts import AuthService
from app.services.history import HistoryService
from app.services.students import StudentService
from app.services.study_progress import StudyProgressService
from tests.db_utils import migrated_engine, seeded_sessionmaker

FAST = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
COOKIE = "myetsi_session"
ORIGIN = {"Origin": "http://localhost:5173"}
PASSWORD = "rain falls in june"


@dataclass
class Accounts:
    db: sessionmaker[Session]
    auth: AuthService
    students: StudentService
    history: HistoryService
    progress: StudyProgressService
    policy: AuthPolicy

    def client(self) -> TestClient:
        return TestClient(app)

    def signed_in(self, username: str, password: str = PASSWORD) -> TestClient:
        """A browser with its own cookie jar, signed in as a new student."""
        client = TestClient(app)
        response = client.post(
            "/api/auth/register", json={"username": username, "password": password}
        )
        assert response.status_code == 201, response.text
        return client


@pytest.fixture
def accounts(tmp_path):
    db = seeded_sessionmaker(migrated_engine(tmp_path))
    passwords = Passwords(FAST)
    policy = AuthPolicy.from_settings(Settings(_env_file=None, auth_cookie_secure=False))
    for name in ("login_per_client", "failed_logins_per_username", "registrations_per_client"):
        setattr(policy, name, SlidingWindowLimiter(0, 60))
    env = Accounts(
        db=db,
        auth=AuthService(db, passwords=passwords),
        students=StudentService(db, passwords),
        history=HistoryService(db),
        progress=StudyProgressService(db),
        policy=policy,
    )
    app.state.auth, app.state.students, app.state.history, app.state.progress = (
        env.auth,
        env.students,
        env.history,
        env.progress,
    )
    app.state.auth_policy = policy
    app.state.tutor_limits = TutorLimits(
        per_client=SlidingWindowLimiter(0, 60), overall=SlidingWindowLimiter(0, 60)
    )
    yield env
    app.state.auth = app.state.students = app.state.history = app.state.progress = None
    app.state.auth_policy = AuthPolicy.from_settings(Settings(_env_file=None))
    app.state.tutor_limits = TutorLimits.from_settings(Settings(_env_file=None))
