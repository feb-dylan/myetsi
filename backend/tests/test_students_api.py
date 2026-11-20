"""Phase 7 Task 3: GET/PUT /api/students/me, password change, account deletion."""

import pytest
from sqlalchemy import func, select

from app.core.rate_limit import SlidingWindowLimiter
from app.models import AuthSession, Conversation, LearningSession, Message, StudentProfile, User
from tests.account_fixtures import COOKIE, ORIGIN, PASSWORD

ME = "/api/students/me"


def code(response) -> str:
    return response.json()["detail"]["code"]


def test_guests_get_401(accounts):
    client = accounts.client()
    for method, path in [("GET", ME), ("PUT", ME), ("DELETE", ME)]:
        response = client.request(method, path, json={})
        assert response.status_code == 401, (method, path)
        assert code(response) == "not_authenticated"


def test_new_student_has_default_preferences(accounts):
    client = accounts.signed_in("aung_aung")
    response = client.get(ME)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["username"] == "aung_aung"
    assert body["profile"] == {
        "grade": None,
        "default_subject": None,
        "preferred_language": "my",
        "speak_answers": True,
        "sound_cues": True,
        "save_history": True,
    }


def test_update_only_changes_fields_that_are_sent(accounts):
    client = accounts.signed_in("aung_aung")
    response = client.put(
        ME,
        json={
            "display_name": "မောင်အောင်",
            "grade": 12,
            "default_subject": "biology",
            "preferred_language": "en",
            "sound_cues": False,
        },
    )
    assert response.status_code == 200
    profile = response.json()["profile"]
    assert response.json()["user"]["display_name"] == "မောင်အောင်"
    assert profile["grade"] == 12 and profile["default_subject"] == "biology"
    assert profile["preferred_language"] == "en"
    assert profile["sound_cues"] is False
    assert profile["speak_answers"] is True  # not sent: unchanged

    again = client.put(ME, json={"save_history": False}).json()
    assert again["profile"]["default_subject"] == "biology"  # still there
    assert again["profile"]["save_history"] is False
    assert client.get(ME).json() == again

    cleared = client.put(ME, json={"display_name": None, "default_subject": None}).json()
    assert cleared["user"]["display_name"] is None
    assert cleared["profile"]["default_subject"] is None


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"grade": 9}, "unsupported_grade"),
        ({"default_subject": "history"}, "invalid_request"),
        ({"preferred_language": "fr"}, "invalid_request"),
        ({"display_name": "bad\x07"}, "invalid_display_name"),
        ({"role": "admin"}, "invalid_request"),  # cannot make yourself an admin
        ({"username": "someone_else"}, "invalid_request"),
    ],
)
def test_invalid_profile_updates(accounts, body, expected):
    client = accounts.signed_in("aung_aung")
    response = client.put(ME, json=body)
    assert response.status_code == 422
    assert code(response) == expected
    assert client.get(ME).json()["user"]["role"] == "student"


def test_profile_changes_from_other_websites_are_refused(accounts):
    client = accounts.signed_in("aung_aung")
    response = client.put(ME, json={"save_history": False}, headers={"Origin": "https://evil.x"})
    assert response.status_code == 403
    assert client.get(ME).json()["profile"]["save_history"] is True


# --- password ---


def test_change_password_signs_out_other_browsers(accounts):
    phone = accounts.signed_in("aung_aung")
    laptop = accounts.client()
    laptop.post("/api/auth/login", json={"username": "aung_aung", "password": PASSWORD})
    assert laptop.get(ME).status_code == 200

    response = phone.put(
        f"{ME}/password",
        json={"current_password": PASSWORD, "new_password": "monsoon season"},
    )
    assert response.status_code == 204
    assert phone.get(ME).status_code == 200  # this browser stays signed in
    assert laptop.get(ME).status_code == 401  # the other one is signed out

    fresh = accounts.client()
    old = fresh.post("/api/auth/login", json={"username": "aung_aung", "password": PASSWORD})
    assert old.status_code == 401
    new = fresh.post(
        "/api/auth/login", json={"username": "aung_aung", "password": "monsoon season"}
    )
    assert new.status_code == 200


def test_change_password_needs_the_current_one_and_follows_the_rules(accounts):
    client = accounts.signed_in("aung_aung")
    wrong = client.put(
        f"{ME}/password", json={"current_password": "nope nope", "new_password": "monsoon season"}
    )
    assert wrong.status_code == 403 and code(wrong) == "wrong_password"
    weak = client.put(
        f"{ME}/password", json={"current_password": PASSWORD, "new_password": "12345678"}
    )
    assert weak.status_code == 422 and code(weak) == "password_too_common"


def test_password_guessing_through_the_profile_is_limited(accounts):
    accounts.policy.failed_logins_per_username = SlidingWindowLimiter(2, 900)
    client = accounts.signed_in("aung_aung")
    body = {"current_password": "guess guess", "new_password": "monsoon season"}
    for _ in range(2):
        assert client.put(f"{ME}/password", json=body).status_code == 403
    blocked = client.put(f"{ME}/password", json={**body, "current_password": PASSWORD})
    assert blocked.status_code == 429


# --- account deletion ---


def test_delete_account_removes_everything_and_signs_out(accounts):
    client = accounts.signed_in("aung_aung")
    other = accounts.signed_in("su_su")
    user_id = accounts.auth.authenticate("aung_aung", PASSWORD).id
    accounts.history.record_exchange(
        user_id,
        None,
        grade=12,
        subject="biology",
        question="q",
        spoken=False,
        answer="a",
        grounded=False,
        sources=[],
    )
    accounts.history.start_study_session(user_id, 12, "biology")

    wrong = client.request("DELETE", ME, json={"password": "not it at all"})
    assert wrong.status_code == 403 and code(wrong) == "wrong_password"

    response = client.request("DELETE", ME, json={"password": PASSWORD}, headers=ORIGIN)
    assert response.status_code == 204
    assert f'{COOKIE}=""' in response.headers["set-cookie"]
    assert client.get(ME).status_code == 401

    with accounts.db() as session:
        assert session.scalars(select(User.username)).all() == ["su_su"]
        for model in (StudentProfile, AuthSession):
            assert session.scalar(select(func.count()).select_from(model)) == 1
        for model in (Conversation, Message, LearningSession):
            assert session.scalar(select(func.count()).select_from(model)) == 0
    assert other.get(ME).status_code == 200
    relogin = accounts.client().post(
        "/api/auth/login", json={"username": "aung_aung", "password": PASSWORD}
    )
    assert relogin.status_code == 401


def test_delete_from_other_websites_is_refused(accounts):
    client = accounts.signed_in("aung_aung")
    response = client.request(
        "DELETE", ME, json={"password": PASSWORD}, headers={"Origin": "https://evil.x"}
    )
    assert response.status_code == 403
    assert client.get(ME).status_code == 200


def test_503_when_accounts_are_down(accounts):
    client = accounts.signed_in("aung_aung")
    from app.main import app

    app.state.auth = app.state.students = None
    response = client.get(ME)
    assert response.status_code == 503
    assert code(response) == "accounts_unavailable"
