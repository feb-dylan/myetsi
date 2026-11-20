"""Phase 7 Task 4: saved conversations, study sessions, and saving from the tutor
(WebSocket and REST). Also the cross-student isolation checks (Task 7)."""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.services.ai_tutor import AITutorService
from app.services.history import make_title
from tests.account_fixtures import COOKIE, ORIGIN
from tests.test_ai_tutor import FakeModel

WS = "/ws/learning-session"
WS_ORIGIN = {"origin": "http://localhost:5173"}
ANSWER = "ရေသည် အရည် ဖြစ်ပါတယ်။"


@pytest.fixture
def tutor():
    model = FakeModel(reply=ANSWER)
    app.state.tutor = AITutorService(model, Settings(_env_file=None))
    yield model
    app.state.tutor = None


def ws_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get(COOKIE)
    return {**WS_ORIGIN, **({"cookie": f"{COOKIE}={token}"} if token else {})}


def start(ws, **extra) -> dict:
    ws.send_json({"type": "start", "grade": 12, "subject": "biology", **extra})
    ready = ws.receive_json()
    assert ready["type"] == "ready"
    return ready


def ask(ws, question: str) -> list[dict]:
    ws.send_json({"type": "ask_text", "question": question})
    messages = []
    while True:
        message = ws.receive_json()
        messages.append(message)
        if message["type"] in ("done", "error"):
            return messages


def save(accounts, client, question="q1", conversation_id=None, subject="biology"):
    me = client.get("/api/students/me").json()["user"]["id"]
    return accounts.history.record_exchange(
        uuid.UUID(me),
        conversation_id,
        grade=12,
        subject=subject,
        question=question,
        spoken=False,
        answer=f"answer to {question}",
        grounded=True,
        sources=[{"textbook": "Biology", "chapter": "Chapter 1", "page": 5}],
    )


# --- saving from the WebSocket learning session ---


def test_guest_session_saves_nothing(accounts, tutor):
    client = accounts.client()
    with client.websocket_connect(WS, headers=WS_ORIGIN) as ws:
        ready = start(ws)
        types = [m["type"] for m in ask(ws, "ရေ ဆိုတာ ဘာလဲ။")]
    assert ready["signed_in"] is False and ready["saving"] is False
    assert "saved" not in types
    with accounts.db() as session:
        from sqlalchemy import func, select

        from app.models import Conversation, LearningSession

        assert session.scalar(select(func.count()).select_from(Conversation)) == 0
        assert session.scalar(select(func.count()).select_from(LearningSession)) == 0


def test_signed_in_session_saves_questions_and_answers(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
        ready = start(ws)
        first = ask(ws, "ရေ ဆိုတာ ဘာလဲ။")
        second = ask(ws, "ဘာကြောင့်လဲ။")
        ws.send_json({"type": "reset"})
        assert ws.receive_json()["type"] == "reset"
        third = ask(ws, "အလင်း ဆိုတာ ဘာလဲ။")

    assert ready["signed_in"] is True and ready["saving"] is True
    saved = [next(m for m in msgs if m["type"] == "saved") for msgs in (first, second, third)]
    assert saved[0]["conversation_id"] == saved[1]["conversation_id"]  # same conversation
    assert saved[2]["conversation_id"] != saved[0]["conversation_id"]  # reset = new one

    listing = client.get("/api/conversations").json()
    assert listing["total"] == 2
    newest, oldest = listing["conversations"]
    assert newest["title"] == "အလင်း ဆိုတာ ဘာလဲ။"
    assert oldest["question_count"] == 2 and oldest["subject"] == "biology"

    detail = client.get(f"/api/conversations/{oldest['id']}").json()
    assert [(m["role"], m["content"]) for m in detail["messages"]] == [
        ("user", "ရေ ဆိုတာ ဘာလဲ။"),
        ("assistant", ANSWER),
        ("user", "ဘာကြောင့်လဲ။"),
        ("assistant", ANSWER),
    ]
    assert detail["messages"][0]["spoken"] is False
    assert detail["messages"][1]["grounded"] is False

    sessions = client.get("/api/learning-sessions").json()["sessions"]
    assert len(sessions) == 1
    assert sessions[0]["questions_asked"] == 3
    assert sessions[0]["subject"] == "biology" and sessions[0]["grade"] == 12
    assert sessions[0]["ended_at"] is not None  # closed with the connection


def test_continue_a_saved_conversation_after_reconnect(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    conversation_id = str(save(accounts, client, "first question"))
    with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
        ready = start(ws, conversation_id=conversation_id)
        saved = next(m for m in ask(ws, "follow-up") if m["type"] == "saved")
    assert ready["conversation_id"] == conversation_id
    assert saved["conversation_id"] == conversation_id
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["question_count"] == 2


def test_cannot_continue_another_students_conversation(accounts, tutor):
    owner = accounts.signed_in("aung_aung")
    theirs = str(save(accounts, owner, "private question"))
    intruder = accounts.signed_in("su_su")
    with intruder.websocket_connect(WS, headers=ws_headers(intruder)) as ws:
        ready = start(ws, conversation_id=theirs)
        saved = next(m for m in ask(ws, "intruder question") if m["type"] == "saved")
    assert ready["conversation_id"] is None
    assert saved["conversation_id"] != theirs  # a new conversation of their own
    detail = owner.get(f"/api/conversations/{theirs}").json()
    assert [m["content"] for m in detail["messages"] if m["role"] == "user"] == ["private question"]


def test_saving_off_means_nothing_is_saved(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    client.put("/api/students/me", json={"save_history": False})
    with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
        ready = start(ws)
        types = [m["type"] for m in ask(ws, "question")]
    assert ready["signed_in"] is True and ready["saving"] is False
    assert "saved" not in types
    assert client.get("/api/conversations").json()["total"] == 0
    assert client.get("/api/learning-sessions").json()["sessions"] == []


def test_changing_subject_starts_a_new_study_session(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
        start(ws)
        ask(ws, "biology question")
        ws.send_json({"type": "set_subject", "subject": "physics"})
        assert ws.receive_json()["type"] == "subject"
        ask(ws, "physics question")
    sessions = client.get("/api/learning-sessions").json()["sessions"]
    assert [(s["subject"], s["questions_asked"]) for s in sessions] == [
        ("physics", 1),
        ("biology", 1),
    ]
    assert all(s["ended_at"] for s in sessions)


def test_visits_without_questions_leave_no_study_session(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    for _ in range(3):  # e.g. opening the page, reconnects
        with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
            start(ws)
            ws.send_json({"type": "set_subject", "subject": "physics"})
            assert ws.receive_json()["type"] == "subject"
    assert client.get("/api/learning-sessions").json()["sessions"] == []


def test_a_saving_failure_does_not_cost_the_answer(accounts, tutor, monkeypatch):
    client = accounts.signed_in("aung_aung")

    def broken(*args, **kwargs):
        raise RuntimeError("database is down")

    monkeypatch.setattr(accounts.history, "record_exchange", broken)
    with client.websocket_connect(WS, headers=ws_headers(client)) as ws:
        start(ws)
        messages = ask(ws, "question")
    types = [m["type"] for m in messages]
    assert "answer" in types and types[-1] == "done" and "saved" not in types


# --- saving from POST /api/ai/ask ---


def test_rest_ask_saves_for_signed_in_students(accounts, tutor):
    client = accounts.signed_in("aung_aung")
    body = {"question": "ရေ ဆိုတာ ဘာလဲ။", "grade": 12, "subject": "chemistry"}
    first = client.post("/api/ai/ask", json=body).json()
    assert first["saved"] is True
    second = client.post(
        "/api/ai/ask",
        json={**body, "question": "next", "conversation_id": first["conversation_id"]},
    ).json()
    assert second["conversation_id"] == first["conversation_id"]
    detail = client.get(f"/api/conversations/{first['conversation_id']}").json()
    assert detail["question_count"] == 2 and detail["subject"] == "chemistry"


def test_rest_ask_for_guests_echoes_the_browser_id(accounts, tutor):
    browser_id = str(uuid.uuid4())
    response = (
        accounts.client()
        .post(
            "/api/ai/ask",
            json={
                "question": "q",
                "grade": 12,
                "subject": "biology",
                "conversation_id": browser_id,
            },
        )
        .json()
    )
    assert response["saved"] is False and response["conversation_id"] == browser_id


# --- conversations API ---


def test_list_paging_and_timestamps(accounts):
    client = accounts.signed_in("aung_aung")
    for i in range(3):
        save(accounts, client, f"question {i}")
    page = client.get("/api/conversations", params={"limit": 2}).json()
    assert page["total"] == 3 and len(page["conversations"]) == 2
    rest = client.get("/api/conversations", params={"limit": 2, "offset": 2}).json()
    assert len(rest["conversations"]) == 1
    stamp = page["conversations"][0]["updated_at"]
    assert datetime.fromisoformat(stamp).tzinfo is not None  # UTC, not local time


def test_sources_are_kept_with_the_saved_answer(accounts):
    client = accounts.signed_in("aung_aung")
    conversation_id = save(accounts, client)
    answer = client.get(f"/api/conversations/{conversation_id}").json()["messages"][1]
    assert answer["sources"] == [{"textbook": "Biology", "chapter": "Chapter 1", "page": 5}]
    assert answer["grounded"] is True


def test_create_and_delete_conversations(accounts):
    client = accounts.signed_in("aung_aung")
    created = client.post(
        "/api/conversations", json={"subject": "physics", "title": "Revision"}, headers=ORIGIN
    )
    assert created.status_code == 201
    body = created.json()
    assert body["title"] == "Revision" and body["subject"] == "physics"
    assert body["question_count"] == 0

    assert client.delete(f"/api/conversations/{body['id']}").status_code == 204
    gone = client.get(f"/api/conversations/{body['id']}")
    assert gone.status_code == 404 and gone.json()["detail"]["code"] == "conversation_not_found"
    assert client.delete(f"/api/conversations/{body['id']}").status_code == 404


def test_delete_all_history_keeps_the_account(accounts):
    client = accounts.signed_in("aung_aung")
    save(accounts, client)
    me = uuid.UUID(client.get("/api/students/me").json()["user"]["id"])
    accounts.history.start_study_session(me, 12, "biology")
    assert client.delete("/api/students/me/history").status_code == 204
    assert client.get("/api/conversations").json()["total"] == 0
    assert client.get("/api/learning-sessions").json()["sessions"] == []
    assert client.get("/api/students/me").status_code == 200


# --- isolation between students (Task 7) ---


def test_students_never_see_or_change_each_others_history(accounts):
    aung = accounts.signed_in("aung_aung")
    su = accounts.signed_in("su_su")
    private = save(accounts, aung, "aung's private question")
    me = uuid.UUID(aung.get("/api/students/me").json()["user"]["id"])
    accounts.history.start_study_session(me, 12, "biology")

    assert su.get("/api/conversations").json() == {"conversations": [], "total": 0}
    assert su.get("/api/learning-sessions").json() == {"sessions": []}
    for method in ("GET", "DELETE"):
        response = su.request(method, f"/api/conversations/{private}")
        assert response.status_code == 404  # same as an id that does not exist
        assert response.json()["detail"]["code"] == "conversation_not_found"
    su.delete("/api/students/me/history")  # only su's own history

    assert aung.get(f"/api/conversations/{private}").status_code == 200
    assert aung.get("/api/learning-sessions").json()["sessions"]


def test_guests_cannot_read_history(accounts):
    client = accounts.client()
    for path in (
        "/api/conversations",
        f"/api/conversations/{uuid.uuid4()}",
        "/api/learning-sessions",
    ):
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "not_authenticated"


def test_invalid_ids_and_limits(accounts):
    client = accounts.signed_in("aung_aung")
    assert client.get("/api/conversations/not-a-uuid").status_code == 422
    assert client.get("/api/conversations", params={"limit": 1000}).status_code == 422


def test_make_title():
    assert make_title("  ရေ   ဆိုတာ\nဘာလဲ။ ") == "ရေ ဆိုတာ ဘာလဲ။"
    long = make_title("က" * 200)
    assert len(long) == 80 and long.endswith("…")
