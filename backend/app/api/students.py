"""Signed-in student endpoints (Phase 7 Tasks 3-4): profile, password, account deletion,
saved conversations and study sessions.

Every route requires a signed-in student (`current_account`) and every query is filtered by
that student's id. Another student's conversation id returns 404, exactly like an unknown id,
so ids cannot be probed.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.auth import (
    Policy,
    TrustedOrigin,
    check_limit,
    current_account,
)
from app.api.errors import api_error, error_responses
from app.core.curriculum import SUPPORTED_GRADES
from app.core.security import hash_token
from app.schemas.auth import Account
from app.schemas.students import (
    AccountDeletion,
    ConversationDetail,
    ConversationList,
    ConversationSummary,
    NewConversation,
    PasswordChange,
    Profile,
    ProfileUpdate,
    SavedMessage,
    StudentResponse,
    StudySession,
    StudySessionList,
)
from app.services import history as history_service
from app.services.accounts import AccountError, AccountInfo
from app.services.history import HistoryService
from app.services.students import StudentInfo, StudentService

router = APIRouter(tags=["students"])

CurrentAccount = Annotated[AccountInfo, Depends(current_account)]


def get_students(request: Request) -> StudentService:
    service = getattr(request.app.state, "students", None)
    if service is None:
        raise api_error(503, "accounts_unavailable", "Accounts are not available right now.")
    return service


def get_history(request: Request) -> HistoryService:
    service = getattr(request.app.state, "history", None)
    if service is None:
        raise api_error(503, "accounts_unavailable", "Accounts are not available right now.")
    return service


Students = Annotated[StudentService, Depends(get_students)]
History = Annotated[HistoryService, Depends(get_history)]


def account_error(exc: AccountError):
    return api_error(exc.status_code, exc.code, exc.message)


def to_student(info: StudentInfo) -> StudentResponse:
    a = info.account
    return StudentResponse(
        user=Account(id=a.id, username=a.username, display_name=a.display_name, role=a.role),
        profile=Profile(
            grade=info.grade,
            default_subject=info.default_subject,
            preferred_language=info.preferred_language,
            speak_answers=info.speak_answers,
            sound_cues=info.sound_cues,
            save_history=info.save_history,
        ),
    )


def clear_session_cookie(response: Response, policy) -> None:
    response.delete_cookie(
        policy.cookie_name, path="/", secure=policy.cookie_secure, httponly=True, samesite="lax"
    )


# --- profile -------------------------------------------------------------------------------


@router.get(
    "/api/students/me",
    response_model=StudentResponse,
    responses=error_responses(401, 503),
)
def get_me(account: CurrentAccount, students: Students) -> StudentResponse:
    """The signed-in student's account and preferences. 401 for guests."""
    info = students.get(account.id)
    if info is None:  # deleted in another tab
        raise api_error(401, "not_authenticated", "Please sign in.")
    return to_student(info)


@router.put(
    "/api/students/me",
    response_model=StudentResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 422, 503),
)
def update_me(body: ProfileUpdate, account: CurrentAccount, students: Students) -> StudentResponse:
    """Change name, grade, usual subject, language or accessibility/privacy settings. Only
    the fields that are sent change."""
    changes = {name: getattr(body, name) for name in body.model_fields_set}
    try:
        info = students.update(account.id, changes)
    except AccountError as exc:
        raise account_error(exc) from None
    if info is None:
        raise api_error(401, "not_authenticated", "Please sign in.")
    return to_student(info)


@router.put(
    "/api/students/me/password",
    status_code=204,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 422, 429, 503),
)
def change_password(
    body: PasswordChange,
    request: Request,
    account: CurrentAccount,
    students: Students,
    policy: Policy,
) -> Response:
    """Change the password (current one required). Other browsers are signed out."""
    check_limit(policy.failed_logins_per_username, account.username)
    token = request.cookies.get(policy.cookie_name)
    try:
        students.change_password(
            account.id,
            body.current_password,
            body.new_password,
            keep_token_hash=hash_token(token) if token else None,
        )
    except AccountError as exc:
        if exc.code == "wrong_password":
            policy.failed_logins_per_username.hit(account.username)
        raise account_error(exc) from None
    return Response(status_code=204)


@router.delete(
    "/api/students/me",
    status_code=204,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 429, 503),
)
def delete_me(
    body: AccountDeletion, account: CurrentAccount, students: Students, policy: Policy
) -> Response:
    """Delete the account and all of its data (profile, history, sessions). The password is
    asked again so this cannot happen by accident or from a borrowed, signed-in computer."""
    check_limit(policy.failed_logins_per_username, account.username)
    try:
        students.delete_account(account.id, body.password)
    except AccountError as exc:
        policy.failed_logins_per_username.hit(account.username)
        raise account_error(exc) from None
    response = Response(status_code=204)
    clear_session_cookie(response, policy)
    return response


@router.delete(
    "/api/students/me/history",
    status_code=204,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 503),
)
def delete_my_history(account: CurrentAccount, history: History) -> Response:
    """Delete all saved conversations and study sessions (the account stays)."""
    history.delete_all(account.id)
    return Response(status_code=204)


# --- conversations -------------------------------------------------------------------------


def to_summary(s: history_service.ConversationSummary) -> ConversationSummary:
    return ConversationSummary(
        id=s.id,
        title=s.title,
        subject=s.subject,
        created_at=s.created_at,
        updated_at=s.updated_at,
        question_count=s.question_count,
    )


def not_found():
    return api_error(404, "conversation_not_found", "Conversation not found.")


@router.get(
    "/api/conversations",
    response_model=ConversationList,
    responses=error_responses(401, 503),
)
def list_conversations(
    account: CurrentAccount,
    history: History,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationList:
    """Saved conversations, most recent first."""
    items, total = history.list_conversations(account.id, limit=limit, offset=offset)
    return ConversationList(conversations=[to_summary(s) for s in items], total=total)


@router.get(
    "/api/conversations/{conversation_id}",
    response_model=ConversationDetail,
    responses=error_responses(401, 404, 503),
)
def get_conversation(
    conversation_id: uuid.UUID, account: CurrentAccount, history: History
) -> ConversationDetail:
    """One saved conversation with every question and answer, oldest first."""
    detail = history.get_conversation(account.id, conversation_id)
    if detail is None:
        raise not_found()
    return ConversationDetail(
        **to_summary(detail.summary).model_dump(),
        messages=[
            SavedMessage(
                id=m.id,
                role=m.role,
                content=m.content,
                spoken=m.spoken,
                grounded=m.grounded,
                sources=m.sources,
                created_at=m.created_at,
            )
            for m in detail.messages
        ],
    )


@router.post(
    "/api/conversations",
    status_code=201,
    response_model=ConversationSummary,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 422, 503),
)
def create_conversation(
    body: NewConversation, account: CurrentAccount, history: History
) -> ConversationSummary:
    """Create an empty conversation. (The tutor also creates one automatically with the
    first saved answer, so the app itself does not need this.)"""
    return to_summary(
        history.create_conversation(
            account.id, grade=SUPPORTED_GRADES[0], subject=body.subject, title=body.title
        )
    )


@router.delete(
    "/api/conversations/{conversation_id}",
    status_code=204,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 404, 503),
)
def delete_conversation(
    conversation_id: uuid.UUID, account: CurrentAccount, history: History
) -> Response:
    if not history.delete_conversation(account.id, conversation_id):
        raise not_found()
    return Response(status_code=204)


# --- study sessions ------------------------------------------------------------------------


@router.get(
    "/api/learning-sessions",
    response_model=StudySessionList,
    responses=error_responses(401, 503),
)
def list_learning_sessions(
    account: CurrentAccount,
    history: History,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> StudySessionList:
    """Study sessions (when, which subject, how many questions), most recent first."""
    return StudySessionList(
        sessions=[
            StudySession(
                id=s.id,
                grade=s.grade,
                subject=s.subject,
                started_at=s.started_at,
                ended_at=s.ended_at,
                questions_asked=s.questions_asked,
            )
            for s in history.list_study_sessions(account.id, limit=limit)
        ]
    )
