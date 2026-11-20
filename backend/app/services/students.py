"""Student profile (Phase 7 Task 3): learning defaults, accessibility preferences, password
change and account deletion. Every method takes the signed-in user's id; there is no way to
name another student."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.curriculum import SUBJECTS, SUPPORTED_GRADES
from app.core.security import Passwords
from app.models import AuthSession, Grade, StudentProfile, Subject, User
from app.services.accounts import (
    AccountError,
    AccountInfo,
    check_new_password,
    normalize_display_name,
    normalize_password,
)

LANGUAGES = ("my", "en")


@dataclass(frozen=True)
class StudentInfo:
    account: AccountInfo
    grade: int | None
    default_subject: str | None
    preferred_language: str
    speak_answers: bool
    sound_cues: bool
    save_history: bool


def wrong_password() -> AccountError:
    return AccountError("wrong_password", "The password is not correct.", 403)


class StudentService:
    def __init__(self, sessions: sessionmaker[Session], passwords: Passwords):
        self._sessions = sessions
        self.passwords = passwords

    @staticmethod
    def _profile(session: Session, user: User) -> StudentProfile:
        if user.profile is None:  # accounts always get one at sign-up; repair if missing
            user.profile = StudentProfile()
            session.flush()
        return user.profile

    def _info(self, session: Session, user: User) -> StudentInfo:
        profile = self._profile(session, user)
        return StudentInfo(
            account=AccountInfo.of(user),
            grade=profile.grade.level if profile.grade else None,
            default_subject=profile.default_subject.code if profile.default_subject else None,
            preferred_language=profile.preferred_language,
            speak_answers=profile.speak_answers,
            sound_cues=profile.sound_cues,
            save_history=profile.save_history,
        )

    def get(self, user_id: uuid.UUID) -> StudentInfo | None:
        with self._sessions() as session:
            user = session.get(User, user_id)
            if user is None:
                return None
            info = self._info(session, user)
            session.commit()
            return info

    def update(self, user_id: uuid.UUID, changes: dict[str, Any]) -> StudentInfo | None:
        """Apply only the fields present in `changes`. None clears display_name, grade and
        default_subject; for the other fields None means "unchanged"."""
        with self._sessions() as session:
            user = session.get(User, user_id)
            if user is None:
                return None
            profile = self._profile(session, user)

            if "display_name" in changes:
                user.display_name = normalize_display_name(changes["display_name"])
            if "grade" in changes:
                level = changes["grade"]
                if level is None:
                    profile.grade_id = None
                else:
                    if level not in SUPPORTED_GRADES:
                        raise AccountError("unsupported_grade", "This grade is not supported.")
                    profile.grade_id = session.scalar(select(Grade.id).where(Grade.level == level))
            if "default_subject" in changes:
                code = changes["default_subject"]
                if code is None:
                    profile.default_subject_id = None
                else:
                    if code not in SUBJECTS:
                        raise AccountError("unsupported_subject", "This subject is not supported.")
                    level = profile.grade.level if profile.grade else SUPPORTED_GRADES[0]
                    profile.default_subject_id = session.scalar(
                        select(Subject.id)
                        .join(Grade)
                        .where(Grade.level == level, Subject.code == code)
                    )
            language = changes.get("preferred_language")
            if language is not None:
                if language not in LANGUAGES:
                    raise AccountError("invalid_request", "Unknown language.")
                profile.preferred_language = language
            for flag in ("speak_answers", "sound_cues", "save_history"):
                if changes.get(flag) is not None:
                    setattr(profile, flag, bool(changes[flag]))

            session.commit()
            session.refresh(profile)
            return self._info(session, user)

    def _check_password(self, user: User, password: str) -> None:
        if not self.passwords.verify(user.password_hash, normalize_password(password)):
            raise wrong_password()

    def change_password(
        self, user_id: uuid.UUID, current: str, new: str, keep_token_hash: str | None
    ) -> None:
        """Change the password and sign out every other browser (a stolen session stops
        working). The browser that made the change stays signed in."""
        with self._sessions() as session:
            user = session.get(User, user_id)
            if user is None:
                raise wrong_password()
            self._check_password(user, current)
            password = check_new_password(new, user.username)
            user.password_hash = self.passwords.hash(password)
            other_sessions = delete(AuthSession).where(AuthSession.user_id == user_id)
            if keep_token_hash:
                other_sessions = other_sessions.where(AuthSession.token_hash != keep_token_hash)
            session.execute(other_sessions)
            session.commit()

    def delete_account(self, user_id: uuid.UUID, password: str) -> None:
        """Delete the account and everything that belongs to it (database cascade)."""
        with self._sessions() as session:
            user = session.get(User, user_id)
            if user is None:
                return
            self._check_password(user, password)
            session.execute(delete(User).where(User.id == user_id))
            session.commit()
