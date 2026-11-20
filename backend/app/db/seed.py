"""Keep the grades/subjects tables in step with app.core.curriculum."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.curriculum import SUBJECTS, SUPPORTED_GRADES
from app.models import Grade, Subject


def ensure_curriculum(session: Session) -> None:
    for level in SUPPORTED_GRADES:
        grade = session.scalar(select(Grade).where(Grade.level == level))
        if grade is None:
            grade = Grade(level=level, name=f"Grade {level}")
            session.add(grade)
            session.flush()
        existing = {
            s.code for s in session.scalars(select(Subject).where(Subject.grade_id == grade.id))
        }
        for info in SUBJECTS.values():
            if info.id not in existing:
                session.add(
                    Subject(
                        grade_id=grade.id, code=info.id, name=info.name_en, name_my=info.name_my
                    )
                )
    session.flush()


def get_subject(session: Session, grade_level: int, code: str) -> Subject | None:
    return session.scalar(
        select(Subject).join(Grade).where(Grade.level == grade_level, Subject.code == code)
    )
