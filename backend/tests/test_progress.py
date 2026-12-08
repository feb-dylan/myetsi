"""Study progress and quiz score persistence ("continue where you stopped")."""

import uuid

import pytest
from sqlalchemy import select

from app.main import app
from app.models import Grade, QuizQuestion, Subject, Textbook, TextbookPart
from app.services.study_material import StudyMaterialService
from tests.account_fixtures import ORIGIN


@pytest.fixture
def book_with_questions(accounts):
    """Create a textbook with 2 summary parts and 3 quiz questions."""
    study = StudyMaterialService(accounts.db, None)
    app.state.study = study
    try:
        with accounts.db() as session:
            grade = session.scalar(select(Grade).where(Grade.level == 12))
            subject = session.scalar(
                select(Subject).where(Subject.grade_id == grade.id, Subject.code == "biology")
            )
            book = Textbook(
                grade_id=grade.id,
                subject_id=subject.id,
                language="en",
                title="Grade 12 Biology",
                source_sha256="a" * 64,
                study_status="ready",
            )
            session.add(book)
            session.flush()

            part1 = TextbookPart(
                textbook_id=book.id,
                position=0,
                chapter="Chapter 1",
                first_page=1,
                last_page=2,
                source_text="Cells are the basic unit of life.",
                summary="Cells are the basic unit of life.",
                status="ready",
            )
            part2 = TextbookPart(
                textbook_id=book.id,
                position=1,
                chapter="Chapter 2",
                first_page=3,
                last_page=4,
                source_text="DNA stores genetic information.",
                summary="DNA stores genetic information.",
                status="ready",
            )
            session.add_all([part1, part2])
            session.flush()

            q1 = QuizQuestion(
                part_id=part1.id,
                position=0,
                question="What is the basic unit of life?",
                options=["Cell", "Atom", "Organ", "Tissue"],
                correct_index=0,
                explanation="The cell is the basic unit of life.",
                page=1,
            )
            q2 = QuizQuestion(
                part_id=part1.id,
                position=1,
                question="Which organelle holds DNA?",
                options=["Nucleus", "Ribosome", "Membrane", "Wall"],
                correct_index=0,
                explanation="Eukaryotic DNA is in the nucleus.",
                page=2,
            )
            q3 = QuizQuestion(
                part_id=part2.id,
                position=0,
                question="What stores genetic information?",
                options=["Water", "DNA", "Lipid", "Salt"],
                correct_index=1,
                explanation="DNA stores genetic information.",
                page=3,
            )
            session.add_all([q1, q2, q3])
            session.commit()
            yield {
                "book_id": str(book.id),
                "question_ids": [str(q1.id), str(q2.id), str(q3.id)],
            }
    finally:
        app.state.study = None


def test_progress_requires_sign_in(accounts):
    client = accounts.client()
    assert client.get("/api/progress").status_code == 401
    assert (
        client.put(
            "/api/progress/summary",
            headers=ORIGIN,
            json={"book_id": str(uuid.uuid4()), "part_index": 0, "total_parts": 1},
        ).status_code
        == 401
    )


def test_summary_progress_saves_and_tracks_resume(accounts, book_with_questions):
    student = accounts.signed_in("ayeaye")
    book_id = book_with_questions["book_id"]

    res = student.put(
        "/api/progress/summary",
        headers=ORIGIN,
        json={
            "book_id": book_id,
            "chapter": "Chapter 1",
            "part_index": 1,
            "total_parts": 2,
            "completed": True,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["saved"] is True
    assert body["progress"]["last_activity"] == "summary"
    assert body["progress"]["summary_part_index"] == 1
    assert body["progress"]["summary_completed"] is True
    assert body["progress"]["chapter"] == "Chapter 1"

    overview = student.get("/api/progress")
    assert overview.status_code == 200
    data = overview.json()
    assert data["saving"] is True
    assert len(data["books"]) == 1
    assert data["books"][0]["book_id"] == book_id


def test_quiz_attempt_lifecycle_resume_and_best_score(accounts, book_with_questions):
    student = accounts.signed_in("mgmg")
    book_id = book_with_questions["book_id"]
    qids = book_with_questions["question_ids"]

    started = student.post(
        "/api/progress/quiz/start",
        headers=ORIGIN,
        json={"book_id": book_id, "chapter": "Chapter 1", "question_ids": qids},
    )
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attempt"]["id"]
    assert started.json()["progress"]["active_attempt_id"] == attempt_id

    # Update after 2 of 3 questions
    mid = student.post(
        f"/api/progress/quiz/{attempt_id}/update",
        headers=ORIGIN,
        json={"current_index": 2, "score": 2, "finished": False},
    )
    assert mid.status_code == 200
    assert mid.json()["attempt"]["current_index"] == 2
    assert mid.json()["attempt"]["finished_at"] is None
    assert mid.json()["progress"]["active_attempt_index"] == 2

    # Resume unfinished quiz returns exact question order & progress
    resumed = student.get(f"/api/progress/quiz/{attempt_id}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["attempt"]["score"] == 2
    assert [q["id"] for q in resumed.json()["questions"]] == qids

    # Finish first attempt with 3/3
    done1 = student.post(
        f"/api/progress/quiz/{attempt_id}/update",
        headers=ORIGIN,
        json={"current_index": 3, "score": 3, "finished": True},
    )
    assert done1.status_code == 200
    p1 = done1.json()["progress"]
    assert p1["quiz_best_score"] == 3
    assert p1["quiz_last_score"] == 3
    assert p1["quiz_total"] == 3
    assert p1["quiz_attempt_count"] == 1
    assert p1["active_attempt_id"] is None

    # Second attempt gets lower score (1/3) -> best stays 3, last becomes 1, count=2
    started2 = student.post(
        "/api/progress/quiz/start",
        headers=ORIGIN,
        json={"book_id": book_id, "chapter": None, "question_ids": qids},
    )
    attempt2_id = started2.json()["attempt"]["id"]
    done2 = student.post(
        f"/api/progress/quiz/{attempt2_id}/update",
        headers=ORIGIN,
        json={"current_index": 3, "score": 1, "finished": True},
    )
    p2 = done2.json()["progress"]
    assert p2["quiz_best_score"] == 3
    assert p2["quiz_last_score"] == 1
    assert p2["quiz_attempt_count"] == 2


def test_cross_student_isolation_and_history_clear(accounts, book_with_questions):
    alice = accounts.signed_in("alice1")
    bob = accounts.signed_in("bob123")
    book_id = book_with_questions["book_id"]
    qids = book_with_questions["question_ids"]

    started = alice.post(
        "/api/progress/quiz/start",
        headers=ORIGIN,
        json={"book_id": book_id, "chapter": None, "question_ids": qids},
    )
    attempt_id = started.json()["attempt"]["id"]

    # Bob cannot read or update Alice's attempt (404 so IDs cannot be probed)
    assert bob.get(f"/api/progress/quiz/{attempt_id}/resume").status_code == 404
    assert (
        bob.post(
            f"/api/progress/quiz/{attempt_id}/update",
            headers=ORIGIN,
            json={"current_index": 1, "score": 1, "finished": False},
        ).status_code
        == 404
    )

    # Alice clearing all history deletes progress & quiz attempts too
    assert alice.delete("/api/students/me/history", headers=ORIGIN).status_code == 204
    overview = alice.get("/api/progress").json()
    assert overview["books"] == []
    assert overview["quiz_attempts"] == []


def test_respects_save_history_off_and_unknown_book(accounts, book_with_questions):
    student = accounts.signed_in("nosave")
    student.put("/api/students/me", headers=ORIGIN, json={"save_history": False})

    res = student.put(
        "/api/progress/summary",
        headers=ORIGIN,
        json={
            "book_id": book_with_questions["book_id"],
            "part_index": 0,
            "total_parts": 2,
            "completed": False,
        },
    )
    assert res.status_code == 200
    assert res.json() == {"saved": False, "progress": None}

    missing = student.put(
        "/api/progress/summary",
        headers=ORIGIN,
        json={
            "book_id": str(uuid.uuid4()),
            "part_index": 0,
            "total_parts": 1,
            "completed": False,
        },
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "book_not_found"
