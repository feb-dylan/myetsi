"""Phase 7 Task 2: POST /api/auth/register, /login, /logout and the signed-in dependencies."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated

import pytest
from argon2 import PasswordHasher
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.auth import AuthPolicy, current_account, optional_account
from app.core.config import Settings
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import Passwords
from app.main import app
from app.models import AuthSession, StudentProfile, User
from app.services.accounts import AccountInfo, AuthService
from tests.db_utils import migrated_engine, seeded_sessionmaker

# Fast Argon2 parameters so the tests do not spend seconds hashing.
FAST = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
COOKIE = "myetsi_session"
ORIGIN = "http://localhost:5173"
STUDENT = {"username": "Aung_Aung", "password": "rain falls in june"}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def env(tmp_path):
    """A migrated database, an AuthService on it, and a configurable client factory."""
    db = seeded_sessionmaker(migrated_engine(tmp_path))
    clock = Clock()
    service = AuthService(db, session_days=30, passwords=Passwords(FAST), clock=clock)

    def make_client(login_ip=0, failed_per_user=0, registrations=0) -> TestClient:
        settings = Settings(_env_file=None, auth_cookie_secure=False)
        policy = AuthPolicy.from_settings(settings)
        policy.login_per_client = SlidingWindowLimiter(login_ip, 300)
        policy.failed_logins_per_username = SlidingWindowLimiter(failed_per_user, 900)
        policy.registrations_per_client = SlidingWindowLimiter(registrations, 3600)
        app.state.auth = service
        app.state.auth_policy = policy
        return TestClient(app)

    class Env:
        pass

    e = Env()
    e.db, e.clock, e.service, e.client = db, clock, service, make_client
    yield e
    app.state.auth = None
    app.state.auth_policy = AuthPolicy.from_settings(Settings(_env_file=None))


def register(client: TestClient, **overrides):
    return client.post("/api/auth/register", json={**STUDENT, **overrides})


def error_code(response) -> str:
    return response.json()["detail"]["code"]


# --- registration ---


def test_register_creates_account_profile_and_signs_in(env):
    client = env.client()
    response = register(client, display_name="  မောင်   အောင်  ")

    assert response.status_code == 201
    user = response.json()["user"]
    assert user["username"] == "aung_aung"  # stored lower-case
    assert user["display_name"] == "မောင် အောင်"  # spaces tidied
    assert user["role"] == "student"
    assert set(user) == {"id", "username", "display_name", "role"}  # never the hash

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert client.cookies.get(COOKIE)

    with env.db() as session:
        stored = session.scalars(select(User)).one()
        assert stored.password_hash.startswith("$argon2id$")
        assert STUDENT["password"] not in stored.password_hash
        profile = session.scalars(select(StudentProfile)).one()
        assert profile.user_id == stored.id and profile.save_history


def test_username_is_case_insensitive_and_unique(env):
    client = env.client()
    assert register(client).status_code == 201
    response = register(client, username="AUNG_aung")
    assert response.status_code == 409
    assert error_code(response) == "username_taken"


@pytest.mark.parametrize(
    "username",
    ["ab", "a" * 33, "has space", "မောင်မောင်", "-starts", "ends.", "semi;colon", ""],
)
def test_invalid_usernames(env, username):
    response = register(env.client(), username=username)
    assert response.status_code == 422
    assert error_code(response) == "invalid_username"


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("tiny7", "password_too_short"),
        ("x" * 129, "password_too_long"),
        ("Password123", "password_too_common"),
        ("12345678", "password_too_common"),
        ("aaaaaaaaaa", "password_too_common"),
        ("AUNG_AUNG", "password_same_as_username"),
    ],
)
def test_password_rules(env, password, code):
    response = register(env.client(), password=password)
    assert response.status_code == 422
    assert error_code(response) == code
    assert password not in response.text  # passwords are never echoed


def test_burmese_password_is_allowed(env):
    client = env.client()
    assert register(client, password="မိုးရွာနေတယ်နော်").status_code == 201
    client.cookies.clear()
    response = client.post(
        "/api/auth/login", json={"username": "aung_aung", "password": "မိုးရွာနေတယ်နော်"}
    )
    assert response.status_code == 200


def test_display_name_with_control_characters_is_rejected(env):
    response = register(env.client(), display_name="bad\x00name")
    assert response.status_code == 422
    assert error_code(response) == "invalid_display_name"


def test_unknown_fields_are_rejected(env):
    response = register(env.client(), role="admin")
    assert response.status_code == 422
    assert error_code(response) == "invalid_request"


# --- login ---


def test_login_sets_a_new_session(env):
    client = env.client()
    register(client)
    first = client.cookies.get(COOKIE)
    client.cookies.clear()

    response = client.post(
        "/api/auth/login", json={"username": " AUNG_AUNG ", "password": STUDENT["password"]}
    )
    assert response.status_code == 200
    assert response.json()["user"]["username"] == "aung_aung"
    second = client.cookies.get(COOKIE)
    assert second and second != first
    with env.db() as session:
        assert session.scalars(select(User)).one().last_login_at is not None


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "aung_aung", "password": "wrong password"},
        {"username": "nobody", "password": STUDENT["password"]},
        {"username": "x", "password": STUDENT["password"]},  # not even a valid username
    ],
)
def test_wrong_credentials_all_look_the_same(env, credentials):
    client = env.client()
    register(client)
    client.cookies.clear()
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 401
    assert response.json()["detail"] == {
        "code": "invalid_credentials",
        "message": "Wrong username or password.",
    }
    assert COOKIE not in response.headers.get("set-cookie", "")


def test_old_password_hashes_are_upgraded_at_login(env):
    client = env.client()
    register(client)
    with env.db() as session:
        old_hash = session.scalars(select(User)).one().password_hash
    env.service.passwords = Passwords(PasswordHasher(time_cost=2, memory_cost=16, parallelism=1))

    client.post("/api/auth/login", json=STUDENT)
    with env.db() as session:
        new_hash = session.scalars(select(User)).one().password_hash
    assert new_hash != old_hash and "t=2" in new_hash


# --- sessions and logout ---


def test_only_the_token_hash_is_stored(env):
    client = env.client()
    register(client)
    token = client.cookies.get(COOKIE)
    with env.db() as session:
        stored = session.scalars(select(AuthSession)).one()
    assert stored.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in stored.token_hash


def test_logout_ends_the_session_on_the_server(env):
    client = env.client()
    register(client)
    token = client.cookies.get(COOKIE)
    assert env.service.account_for_token(token) is not None

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    assert f'{COOKIE}=""' in response.headers["set-cookie"]  # cookie cleared
    assert env.service.account_for_token(token) is None  # a copied cookie is useless now
    with env.db() as session:
        assert session.scalars(select(AuthSession)).all() == []


def test_logout_without_a_session_still_succeeds(env):
    assert env.client().post("/api/auth/logout").status_code == 204


def test_sessions_expire(env):
    client = env.client()
    register(client)
    token = client.cookies.get(COOKIE)
    env.clock.now += timedelta(days=29, hours=23)
    assert env.service.account_for_token(token) is not None
    env.clock.now += timedelta(hours=2)
    assert env.service.account_for_token(token) is None
    with env.db() as session:  # expired session removed
        assert session.scalars(select(AuthSession)).all() == []


def test_garbage_tokens_are_ignored(env):
    assert env.service.account_for_token("not-a-real-token") is None
    assert env.service.account_for_token("") is None
    assert env.service.account_for_token("x" * 10_000) is None


# --- rate limits ---


def test_wrong_passwords_lock_that_username_for_a_while(env):
    client = env.client(failed_per_user=3)
    register(client)
    register(client, username="su_su")
    client.cookies.clear()
    wrong = {"username": "aung_aung", "password": "wrong password"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=wrong).status_code == 401

    blocked = client.post("/api/auth/login", json=STUDENT)  # even the right password waits
    assert blocked.status_code == 429
    assert error_code(blocked) == "rate_limited"
    assert int(blocked.headers["retry-after"]) > 0
    other = client.post("/api/auth/login", json={**STUDENT, "username": "su_su"})
    assert other.status_code == 200  # other students are not affected


def test_login_attempts_per_ip_are_limited(env):
    client = env.client(login_ip=2)
    for _ in range(2):
        client.post("/api/auth/login", json={"username": "nobody", "password": "whatever1"})
    response = client.post("/api/auth/login", json=STUDENT)
    assert response.status_code == 429
    assert error_code(response) == "rate_limited"


def test_registrations_per_ip_are_limited(env):
    client = env.client(registrations=2)
    assert register(client, username="x").status_code == 422  # failures do not count
    assert register(client).status_code == 201
    assert register(client, username="su_su").status_code == 201
    response = register(client, username="mya_mya")
    assert response.status_code == 429
    assert error_code(response) == "rate_limited"


# --- cross-site requests and availability ---


@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login", "/api/auth/logout"])
def test_other_websites_are_refused(env, path):
    response = env.client().post(path, json=STUDENT, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert error_code(response) == "forbidden_origin"


def test_the_app_origin_is_allowed(env):
    response = env.client().post("/api/auth/register", json=STUDENT, headers={"Origin": ORIGIN})
    assert response.status_code == 201


def test_the_same_address_is_allowed(env):
    # The tunnel keeps the browser's Host header; TestClient's host is "testserver".
    response = env.client().post(
        "/api/auth/register", json=STUDENT, headers={"Origin": "https://testserver"}
    )
    assert response.status_code == 201


def test_accounts_unavailable_without_database(env):
    client = env.client()
    app.state.auth = None
    response = register(client)
    assert response.status_code == 503
    assert error_code(response) == "accounts_unavailable"


# --- dependencies used by later endpoints (profile, history) ---


@pytest.fixture
def whoami(env):
    test_app = FastAPI()
    test_app.state.auth = env.service
    test_app.state.auth_policy = AuthPolicy.from_settings(
        Settings(_env_file=None, auth_cookie_secure=False)
    )

    @test_app.get("/required")
    def required(account: Annotated[AccountInfo, Depends(current_account)]):
        return {"username": account.username}

    @test_app.get("/optional")
    def optional(account: Annotated[AccountInfo | None, Depends(optional_account)]):
        return {"username": account.username if account else None}

    return test_app


def test_current_account_dependency(env, whoami):
    token = env.service.create_session(env.service.register("su_su", "monsoon season").id).token
    client = TestClient(whoami)

    assert client.get("/required").status_code == 401
    assert client.get("/required").json()["detail"]["code"] == "not_authenticated"
    assert client.get("/optional").json() == {"username": None}

    client.cookies.set(COOKIE, token)
    assert client.get("/required").json() == {"username": "su_su"}
    assert client.get("/optional").json() == {"username": "su_su"}

    client.cookies.set(COOKIE, "forged")
    assert client.get("/required").status_code == 401


def test_current_account_is_503_when_accounts_are_down(whoami):
    whoami.state.auth = None
    response = TestClient(whoami).get("/required")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "accounts_unavailable"
