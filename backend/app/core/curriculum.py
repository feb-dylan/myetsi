"""Supported grades and subjects.

Phase 3 starts with Grade 12 only (decided with the user). Later phases move this to the
database (`grades`, `subjects` tables, plan section 4).
"""

from dataclasses import dataclass
from typing import Literal

SubjectId = Literal["myanmar", "english", "mathematics", "physics", "chemistry", "biology"]

#: Language of the student's questions and the tutor's answers. Textbooks are tagged with
#: the language they are written in, and the tutor searches only books in this language.
Language = Literal["my", "en"]
LANGUAGES: tuple[Language, ...] = ("my", "en")

#: "book": answers come from the subject's textbook (with citations) when it covers the
#: question. "free": general-knowledge questions, no textbook search.
Mode = Literal["book", "free"]


@dataclass(frozen=True)
class Subject:
    id: SubjectId
    name_en: str
    name_my: str


SUPPORTED_GRADES: tuple[int, ...] = (12,)

SUBJECTS: dict[SubjectId, Subject] = {
    s.id: s
    for s in (
        Subject("myanmar", "Myanmar", "မြန်မာစာ"),
        Subject("english", "English", "အင်္ဂလိပ်စာ"),
        Subject("mathematics", "Mathematics", "သင်္ချာ"),
        Subject("physics", "Physics", "ရူပဗေဒ"),
        Subject("chemistry", "Chemistry", "ဓာတုဗေဒ"),
        Subject("biology", "Biology", "ဇီဝဗေဒ"),
    )
}
