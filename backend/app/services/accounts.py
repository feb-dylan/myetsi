"""Student accounts (Phase 7): registration, login, and login sessions.

Decided 2026-11-20: username + password (no email), Argon2id hashes, opaque session tokens.
Errors carry stable codes; the API maps them to HTTP responses and the frontend to Burmese
messages. Passwords and session tokens are never logged.
"""

import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import Passwords, hash_token, new_session_token
from app.models import AuthSession, StudentProfile, User
from app.models.base import utcnow

USERNAME_MIN = 3
USERNAME_MAX = 32
# Lower-case English letters, digits and . _ - ; starts and ends with a letter or digit.
# ASCII only: easy to type on any keyboard and no look-alike Unicode characters.
USERNAME_RE = re.compile(r"[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?")
PASSWORD_MIN = 8
PASSWORD_MAX = 128
DISPLAY_NAME_MAX = 100
# How often last_seen_at is written (not on every request).
LAST_SEEN_RESOLUTION = timedelta(minutes=5)

# Passwords that attackers try first. Long symbol rules are hard to type with a screen
# reader, so instead of composition rules we require length and block the obvious ones.
COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password123",
        "passw0rd",
        "12345678",
        "123456789",
        "1234567890",
        "0123456789",
        "87654321",
        "11111111",
        "00000000",
        "12341234",
        "11223344",
        "abcd1234",
        "abc12345",
        "1q2w3e4r",
        "qwertyui",
        "qwerty123",
        "qwerty12",
        "asdfghjk",
        "iloveyou",
        "football",
        "baseball",
        "sunshine",
        "princess",
        "superman",
        "welcome1",
        "letmein1",
        "myanmar1",
        "myanmar123",
        "yangon123",
        "mandalay",
        "myetsi123",
    }
)


class AccountError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def normalize_username(raw: str) -> str:
    username = raw.strip().lower()
    if not USERNAME_MIN <= len(username) <= USERNAME_MAX or USERNAME_RE.fullmatch(username) is None:
        raise AccountError(
            "invalid_username",
            f"Username must be {USERNAME_MIN}-{USERNAME_MAX} English letters, digits, '.', '_' "
            "or '-', starting and ending with a letter or digit.",
        )
    return username


def normalize_password(password: str) -> str:
    # NFKC so the same password typed on different keyboards (composed / decomposed
    # characters) still matches. Spaces are kept: they are part of the password.
    return unicodedata.normalize("NFKC", password)


def check_new_password(password: str, username: str) -> str:
    password = normalize_password(password)
    if len(password) < PASSWORD_MIN:
        raise AccountError(
            "password_too_short", f"Password must be at least {PASSWORD_MIN} characters."
        )
    if len(password) > PASSWORD_MAX:
        raise AccountError(
            "password_too_long", f"Password must be at most {PASSWORD_MAX} characters."
        )
    if password.lower() in COMMON_PASSWORDS or len(set(password)) == 1:
        raise AccountError("password_too_common", "This password is too easy to guess.")
    if password.lower() == username:
        raise AccountError("password_same_as_username", "Password must differ from the username.")
    return password


def normalize_display_name(raw: str | None) -> str | None:
    if raw is None:
        return None
    name = " ".join(unicodedata.normalize("NFC", raw).split())
    if not name:
        return None
    if len(name) > DISPLAY_NAME_MAX or any(unicodedata.category(c) == "Cc" for c in name):
        raise AccountError(
            "invalid_display_name", f"Name must be at most {DISPLAY_NAME_MAX} characters."
        )
    return name


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes even for timezone-aware columns; they are UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


@dataclass(frozen=True)
class AccountInfo:
    """What the API may show about a user (never the password hash)."""

    id: uuid.UUID
    username: str
    display_name: str | None
    role: str

    @classmethod
    def of(cls, user: User) -> "AccountInfo":
        return cls(user.id, user.username, user.display_name, user.role)


@dataclass(frozen=True)
class NewSession:
    token: str
    expires_at: datetime


class AuthService:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        session_days: int = 30,
        passwords: Passwords | None = None,
        clock: Callable[[], datetime] = utcnow,
    ):
        self._sessions = sessions
        self.session_lifetime = timedelta(days=session_days)
        self.passwords = passwords or Passwords()
        self._clock = clock

    # --- accounts ---

    def register(
        self, username: str, password: str, display_name: str | None = None
    ) -> AccountInfo:
        username = normalize_username(username)
        password = check_new_password(password, username)
        name = normalize_display_name(display_name)
        with self._sessions() as session:
            if session.scalar(select(User.id).where(User.username == username)) is not None:
                raise self._taken()
        password_hash = self.passwords.hash(password)  # slow: outside the transaction
        with self._sessions() as session:
            user = User(username=username, password_hash=password_hash, display_name=name)
            user.profile = StudentProfile()
            session.add(user)
            try:
                session.commit()
            except IntegrityError:  # registered at the same moment by someone else
                session.rollback()
                raise self._taken() from None
            return AccountInfo.of(user)

    @staticmethod
    def _taken() -> AccountError:
        return AccountError("username_taken", "This username is already in use.", 409)

    def authenticate(self, username: str, password: str) -> AccountInfo | None:
        """The account for these credentials, or None. Unknown usernames take as long as
        wrong passwords, and both give the same answer."""
        password = normalize_password(password)
        try:
            username = normalize_username(username)
        except AccountError:
            self.passwords.burn(password)
            return None
        with self._sessions() as session:
            user = session.scalar(select(User).where(User.username == username))
            if user is None:
                self.passwords.burn(password)
                return None
            if not self.passwords.verify(user.password_hash, password):
                return None
            if self.passwords.needs_rehash(user.password_hash):
                user.password_hash = self.passwords.hash(password)
            now = self._clock()
            user.last_login_at = now
            # Tidy up this student's expired sessions.
            session.execute(
                delete(AuthSession).where(
                    AuthSession.user_id == user.id, AuthSession.expires_at <= now
                )
            )
            session.commit()
            return AccountInfo.of(user)

    # --- login sessions ---

    def create_session(self, user_id: uuid.UUID) -> NewSession:
        token = new_session_token()
        now = self._clock()
        expires_at = now + self.session_lifetime
        with self._sessions() as session:
            session.add(
                AuthSession(
                    user_id=user_id,
                    token_hash=hash_token(token),
                    created_at=now,
                    expires_at=expires_at,
                    last_seen_at=now,
                )
            )
            session.commit()
        return NewSession(token, expires_at)

    def account_for_token(self, token: str | None) -> AccountInfo | None:
        """The signed-in account for a session cookie, or None if missing/expired/revoked."""
        if not token or len(token) > 200:
            return None
        now = self._clock()
        with self._sessions() as session:
            auth_session = session.scalar(
                select(AuthSession).where(AuthSession.token_hash == hash_token(token))
            )
            if auth_session is None:
                return None
            if as_utc(auth_session.expires_at) <= now:
                session.delete(auth_session)
                session.commit()
                return None
            last_seen = auth_session.last_seen_at
            if last_seen is None or now - as_utc(last_seen) >= LAST_SEEN_RESOLUTION:
                auth_session.last_seen_at = now
                session.commit()
            return AccountInfo.of(auth_session.user)

    def revoke_session(self, token: str | None) -> None:
        if not token or len(token) > 200:
            return
        with self._sessions() as session:
            session.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
            session.commit()
