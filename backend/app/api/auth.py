"""Sign-up, login and logout (Phase 7), plus the "who is signed in" dependencies.

The login is an opaque random token in an httpOnly cookie (JavaScript cannot read it, so an
injected script cannot steal it). SameSite=Lax plus an Origin check on every state-changing
request blocks cross-site request forgery, including forced logins into another account.
Accounts are optional: guests keep using the tutor without signing in.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.errors import api_error, error_responses
from app.core.config import Settings
from app.core.origins import origin_allowed
from app.core.rate_limit import SlidingWindowLimiter, client_key
from app.schemas.auth import Account, AuthResponse, LoginRequest, RegisterRequest
from app.services.accounts import AccountError, AccountInfo, AuthService, NewSession

router = APIRouter(prefix="/api/auth", tags=["accounts"])


@dataclass
class AuthPolicy:
    cookie_name: str
    cookie_secure: bool
    trusted_origins: list[str]
    allow_same_origin: bool
    login_per_client: SlidingWindowLimiter
    """All login attempts from one IP (a school lab shares one IP, so this is generous)."""
    failed_logins_per_username: SlidingWindowLimiter
    """Wrong passwords for one username, from anywhere: stops password guessing."""
    registrations_per_client: SlidingWindowLimiter

    @classmethod
    def from_settings(cls, settings: Settings) -> "AuthPolicy":
        return cls(
            cookie_name=settings.auth_cookie_name,
            cookie_secure=settings.auth_cookie_secure,
            trusted_origins=settings.cors_origins,
            allow_same_origin=settings.allow_same_origin,
            login_per_client=SlidingWindowLimiter(settings.auth_login_attempts_per_client, 300),
            failed_logins_per_username=SlidingWindowLimiter(
                settings.auth_failed_logins_per_username, 900
            ),
            registrations_per_client=SlidingWindowLimiter(
                settings.auth_registrations_per_client_per_hour, 3600
            ),
        )


def get_policy(request: Request) -> AuthPolicy:
    return request.app.state.auth_policy


def get_auth(request: Request) -> AuthService:
    auth = getattr(request.app.state, "auth", None)
    if auth is None:
        raise api_error(503, "accounts_unavailable", "Accounts are not available right now.")
    return auth


def require_trusted_origin(
    request: Request, policy: Annotated[AuthPolicy, Depends(get_policy)]
) -> None:
    """Refuse state-changing requests sent by other websites. Browsers always send Origin on
    cross-site POST/PUT/DELETE; requests without it (curl, tests) are not from a browser.
    The rule is in app/core/origins.py."""
    if not origin_allowed(
        request.headers.get("origin"),
        request.headers.get("host"),
        allowed=policy.trusted_origins,
        allow_same_origin=policy.allow_same_origin,
    ):
        raise api_error(403, "forbidden_origin", "Requests from this website are not allowed.")


Auth = Annotated[AuthService, Depends(get_auth)]
Policy = Annotated[AuthPolicy, Depends(get_policy)]
TrustedOrigin = Depends(require_trusted_origin)


def optional_account(request: Request, policy: Policy) -> AccountInfo | None:
    """The signed-in account, or None for guests (and when accounts are unavailable)."""
    auth = getattr(request.app.state, "auth", None)
    if auth is None:
        return None
    return auth.account_for_token(request.cookies.get(policy.cookie_name))


def current_account(
    account: Annotated[AccountInfo | None, Depends(optional_account)], request: Request
) -> AccountInfo:
    """The signed-in account; 401 not_authenticated otherwise."""
    if account is None:
        get_auth(request)  # 503 rather than 401 when accounts are down
        raise api_error(401, "not_authenticated", "Please sign in.")
    return account


def set_session_cookie(response: Response, policy: AuthPolicy, new_session: NewSession) -> None:
    response.set_cookie(
        policy.cookie_name,
        new_session.token,
        expires=new_session.expires_at,
        path="/",
        secure=policy.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def to_response(account: AccountInfo) -> AuthResponse:
    return AuthResponse(
        user=Account(
            id=account.id,
            username=account.username,
            display_name=account.display_name,
            role=account.role,
        )
    )


def check_limit(limiter: SlidingWindowLimiter, key: str) -> None:
    wait = limiter.retry_after(key)
    if wait is not None:
        raise api_error(429, "rate_limited", "Too many attempts. Please wait.", retry_after=wait)


@router.post(
    "/register",
    status_code=201,
    response_model=AuthResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(403, 409, 422, 429, 503),
)
def register(
    body: RegisterRequest, request: Request, response: Response, auth: Auth, policy: Policy
) -> AuthResponse:
    """Create a student account and sign in. Username and password only (no email)."""
    key = client_key(request)
    check_limit(policy.registrations_per_client, key)
    try:
        account = auth.register(body.username, body.password, body.display_name)
    except AccountError as exc:
        raise api_error(exc.status_code, exc.code, exc.message) from None
    policy.registrations_per_client.hit(key)  # only successful sign-ups count
    set_session_cookie(response, policy, auth.create_session(account.id))
    return to_response(account)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[TrustedOrigin],
    responses=error_responses(401, 403, 422, 429, 503),
)
def login(
    body: LoginRequest, request: Request, response: Response, auth: Auth, policy: Policy
) -> AuthResponse:
    """Sign in. Wrong username and wrong password give the same 401 invalid_credentials."""
    key = client_key(request)
    check_limit(policy.login_per_client, key)
    policy.login_per_client.hit(key)
    username_key = body.username.strip().lower()
    check_limit(policy.failed_logins_per_username, username_key)
    account = auth.authenticate(body.username, body.password)
    if account is None:
        policy.failed_logins_per_username.hit(username_key)
        raise api_error(401, "invalid_credentials", "Wrong username or password.")
    set_session_cookie(response, policy, auth.create_session(account.id))
    return to_response(account)


@router.post(
    "/logout",
    status_code=204,
    dependencies=[TrustedOrigin],
    responses=error_responses(403, 503),
)
def logout(request: Request, auth: Auth, policy: Policy) -> Response:
    """Sign out this browser: the session is deleted on the server, not just the cookie.
    Always succeeds, even if the browser was not signed in."""
    auth.revoke_session(request.cookies.get(policy.cookie_name))
    response = Response(status_code=204)
    response.delete_cookie(
        policy.cookie_name,
        path="/",
        secure=policy.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response
