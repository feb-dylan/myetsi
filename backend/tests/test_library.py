"""Library: helper uploads, summaries and quizzes made once, answers checked without AI."""

import asyncio
import json
import uuid

import pytest
from sqlalchemy import select

from app.core.rate_limit import SlidingWindowLimiter
from app.main import app
from app.models import QuizQuestion, Textbook, TextbookPart, User
from app.services.llm.base import Completion, LanguageModel, LLMTimeoutError
from app.services.quiz_answers import understand_answer
from app.services.study_material import (
    StudyMaterialService,
    parse_study_reply,
    split_into_parts,
)
from tests.account_fixtures import ORIGIN

EN_BOOK = """# Chapter 1 Cells

<!-- page 1 -->
The cell is the basic unit of life. Prokaryotic cells have no nucleus.

<!-- page 2 -->
Eukaryotic cells have a nucleus and membrane-enclosed organelles.

# Chapter 2 DNA

<!-- page 22 -->
In DNA, adenine pairs with thymine by two hydrogen bonds. Guanine pairs with cytosine.
"""

GOOD_REPLY = {
    "summary": "Cells are the basic unit of life. Some have a nucleus.",
    "questions": [
        {
            "question": "What is the basic unit of life?",
            "options": ["A. The cell", "The atom", "The organ", "The tissue"],
            "answer": 1,
            "explanation": "The text says the cell is the basic unit of life.",
        },
        {"question": "Broken", "options": ["only", "three", "options"], "answer": 1},
    ],
}


class StudyModel(LanguageModel):
    name = "fake-study"

    def __init__(self, replies: list[object]):
        self.replies = list(replies)
        self.calls = 0

    async def complete(self, messages, *, max_tokens, temperature):
        self.calls += 1
        reply = self.replies.pop(0) if self.replies else GOOD_REPLY
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else "```json\n" + json.dumps(reply) + "\n```"
        return Completion(text, "fake-study", 5, "stop")

    async def aclose(self):
        pass


async def no_sleep(_seconds):
    return None


def make_study(db, model) -> StudyMaterialService:
    return StudyMaterialService(db, model, seconds_between_requests=0, sleep=no_sleep)


@pytest.fixture
def library(accounts):
    model = StudyModel([])
    study = make_study(accounts.db, model)
    app.state.study = study
    yield accounts, study, model
    app.state.study = None


def make_helper(accounts, username="helper1"):
    client = accounts.signed_in(username)
    with accounts.db.begin() as session:
        session.scalar(select(User).where(User.username == username)).role = "admin"
    return client


def upload(client, text=EN_BOOK, name="cells.md", title="Cells and DNA"):
    return client.post(
        "/api/library/books",
        params={"title": title, "subject": "biology"},
        content=text.encode("utf-8"),
        headers={**ORIGIN, "X-File-Name": name, "Content-Type": "text/markdown"},
    )


# --- pure helpers -------------------------------------------------------------------------


def test_parts_never_span_chapters_and_respect_the_size_limit():
    chunks = [("Ch 1", 1, "a" * 400), ("Ch 1", 2, "b" * 400), ("Ch 2", 3, "c" * 100)]
    parts = split_into_parts(chunks, max_chars=600)
    assert [(p.chapter, p.first_page, p.last_page) for p in parts] == [
        ("Ch 1", 1, 1),
        ("Ch 1", 2, 2),
        ("Ch 2", 3, 3),
    ]


def test_parse_reply_keeps_valid_questions_and_strips_option_letters():
    parsed = parse_study_reply("Here it is: " + json.dumps(GOOD_REPLY))
    assert parsed is not None
    assert parsed.summary.startswith("Cells are")
    assert len(parsed.questions) == 1  # the broken one is dropped
    q = parsed.questions[0]
    assert q.options[0] == "The cell"
    assert q.correct_index == 0


@pytest.mark.parametrize("reply", ["not json", "{}", '{"summary": ""}', "[1, 2]"])
def test_parse_reply_rejects_unusable_replies(reply):
    assert parse_study_reply(reply) is None


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("B", 1),
        ("bee.", 1),
        ("Option C", 2),
        ("the answer is d", 3),
        ("the second one", 1),
        ("I think it's cytosine", 3),
        ("hmm", None),
        ("a or b", None),
    ],
)
def test_understand_english_answers(said, expected):
    options = ["Adenine", "Thymine", "Guanine", "Cytosine"]
    assert understand_answer(said, options, "en") == expected


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("က", 0),
        ("ကကြီး", 0),
        ("ခခွေး", 1),
        ("အဖြေက ခ ပါ", 1),
        ("ဂငယ်", 2),
        ("၃", 2),
        ("နံပါတ်လေး", 3),
        ("ဒုတိယ", 1),
        ("ဂွာနင်း", 2),
        ("ကာ", 0),
        ("ခါ", 1),
        ("မာ", None),
        ("ဘာမှန်းမသိဘူး", None),
    ],
)
def test_understand_burmese_answers(said, expected):
    options = ["အဒီနင်း", "သိုင်မင်း", "ဂွာနင်း", "ဆိုက်တိုစင်း"]
    assert understand_answer(said, options, "my") == expected


# --- making the material ------------------------------------------------------------------


def test_upload_makes_parts_summaries_and_questions(library):
    accounts, study, model = library
    helper = make_helper(accounts)
    response = upload(helper)
    assert response.status_code == 201, response.text
    book = response.json()
    assert book["language"] == "en"
    assert book["status"] == "queued"
    assert [c["name"] for c in book["chapters"]] == ["Chapter 1 Cells", "Chapter 2 DNA"]

    asyncio.run(study.prepare(uuid.UUID(book["id"])))
    assert model.calls == 2  # one request per part
    with accounts.db() as session:
        assert session.scalar(select(Textbook.study_status)) == "ready"
        assert session.query(TextbookPart).count() == 2
        assert session.query(QuizQuestion).count() == 2

    listed = accounts.client().get("/api/library/books").json()
    assert listed["can_manage"] is False  # guests cannot manage books
    assert listed["books"][0]["parts_ready"] == 2


def test_a_part_that_keeps_failing_is_marked_failed_and_the_rest_continue(accounts):
    model = StudyModel([LLMTimeoutError("t"), "nonsense", "still nonsense"])
    study = make_study(accounts.db, model)
    app.state.study = study
    try:
        helper = make_helper(accounts)
        book_id = upload(helper).json()["id"]
        asyncio.run(study.prepare(uuid.UUID(book_id)))
    finally:
        app.state.study = None
    with accounts.db() as session:
        statuses = [p.status for p in session.scalars(select(TextbookPart).order_by("position"))]
        assert statuses == ["failed", "ready"]
        assert session.scalar(select(Textbook.study_status)) == "ready"


def test_the_worker_waits_for_the_shared_ai_limit(accounts):
    limit = SlidingWindowLimiter(1, 60)
    limit.hit("*")  # a student just used the only request of this minute
    waits: list[float] = []

    async def record(seconds):
        waits.append(seconds)
        limit._hits.clear()  # time passes

    study = StudyMaterialService(
        accounts.db, StudyModel([]), overall_limit=limit, seconds_between_requests=0, sleep=record
    )
    asyncio.run(study._wait_turn())
    assert waits and waits[0] > 50


# --- reading and answering ----------------------------------------------------------------


@pytest.fixture
def ready_book(library):
    accounts, study, _ = library
    helper = make_helper(accounts)
    book_id = upload(helper).json()["id"]
    asyncio.run(study.prepare(uuid.UUID(book_id)))
    return accounts, book_id


def test_summary_of_one_chapter_with_voice_segments(ready_book):
    accounts, book_id = ready_book
    response = accounts.client().get(
        f"/api/library/books/{book_id}/summary", params={"chapter": "Chapter 2 DNA"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["language"] == "en"
    assert len(body["parts"]) == 1
    assert body["parts"][0]["first_page"] == 22
    assert body["parts"][0]["segments"]


def test_quiz_hides_answers_and_checks_index_and_spoken_text(ready_book):
    accounts, book_id = ready_book
    client = accounts.client()
    quiz = client.get(f"/api/library/books/{book_id}/quiz", params={"count": 5}).json()
    assert len(quiz["questions"]) == 2
    question = quiz["questions"][0]
    assert "answer" not in question and "correct_index" not in question

    # Options are shuffled when saved, so look up where the right answer ended up.
    right_index = question["options"].index("The cell")
    wrong_letter = "ABCD"[(right_index + 1) % 4]
    url = f"/api/library/quiz/{question['id']}/answer"
    right = client.post(url, json={"index": right_index}).json()
    assert right["correct"] is True and right["explanation"]
    wrong = client.post(url, json={"text": f"option {wrong_letter}"}).json()
    assert wrong["understood"] is True and wrong["correct"] is False
    assert wrong["correct_option"] == "The cell"
    unclear = client.post(url, json={"text": "umm"}).json()
    assert unclear == {
        "understood": False,
        "chosen_index": None,
        "correct": None,
        "correct_index": None,
        "correct_option": None,
        "explanation": None,
        "page": None,
        "last_page": None,
    }
    assert client.post(url, json={"index": 1, "text": "b"}).status_code == 422


# --- permissions and errors ---------------------------------------------------------------


def test_only_helpers_can_upload_or_delete(library):
    accounts, *_ = library
    assert upload(accounts.client()).status_code == 401
    student = accounts.signed_in("student1")
    assert upload(student).json()["detail"]["code"] == "forbidden"
    helper = make_helper(accounts)
    book_id = upload(helper).json()["id"]
    assert student.delete(f"/api/library/books/{book_id}", headers=ORIGIN).status_code == 403
    assert helper.delete(f"/api/library/books/{book_id}", headers=ORIGIN).status_code == 204
    with accounts.db() as session:
        assert session.query(TextbookPart).count() == 0


def test_upload_errors_have_clear_codes(library):
    accounts, *_ = library
    helper = make_helper(accounts)
    assert upload(helper, name="book.docx").json()["detail"]["code"] == "unsupported_type"
    assert upload(helper).status_code == 201
    again = upload(helper, title="Same file")
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_added"
