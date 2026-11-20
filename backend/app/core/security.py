"""Password hashing and session tokens (Phase 7).

Passwords: Argon2id via argon2-cffi. Parameters are the OWASP minimum for Argon2id
(19 MiB memory, 2 passes, 1 lane): strong against offline guessing, yet light enough for a
512 MB free-tier server. Hashing runs at most `max_concurrent` at a time so a burst of logins
cannot exhaust memory. Each stored hash carries its own salt and parameters, so the
parameters can be raised later and old hashes are upgraded at the next login.

Session tokens: 32 random bytes (URL-safe text) given to the browser in a cookie. The
database stores only their SHA-256, so a leaked database cannot be used to sign in.
"""

import hashlib
import secrets
import threading

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

DEFAULT_HASHER = PasswordHasher(
    time_cost=2, memory_cost=19 * 1024, parallelism=1, hash_len=32, salt_len=16, type=Type.ID
)


class Passwords:
    def __init__(self, hasher: PasswordHasher = DEFAULT_HASHER, *, max_concurrent: int = 2):
        self._hasher = hasher
        self._slots = threading.BoundedSemaphore(max(1, max_concurrent))
        self._dummy_hash: str | None = None

    def hash(self, password: str) -> str:
        with self._slots:
            return self._hasher.hash(password)

    def verify(self, stored_hash: str, password: str) -> bool:
        with self._slots:
            try:
                return self._hasher.verify(stored_hash, password)
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                return False

    def needs_rehash(self, stored_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(stored_hash)
        except InvalidHashError:
            return True

    def burn(self, password: str) -> None:
        """Spend the same time as a real check when the username does not exist, so response
        timing does not reveal which usernames are registered."""
        if self._dummy_hash is None:
            self._dummy_hash = self.hash(secrets.token_urlsafe(16))
        self.verify(self._dummy_hash, password)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
