"""Prompt for making study material (summary + quiz) from one part of a textbook.

One request per part returns both, as JSON, so a whole book needs as few requests as
possible (the free AI service allows 10 a minute for the whole app). Everything is made
only from the given textbook text, in the book's own language, and written to be heard.
"""

STUDY_PROMPT_VERSION = "2026-11-30.1"
QUESTIONS_PER_PART = 3

_SYSTEM = """\
You prepare study material for blind and visually impaired Grade 12 students in Myanmar. \
Students LISTEN to everything through a screen reader or text-to-speech; they cannot see \
anything.

Rules:
- Use ONLY the textbook text you are given. Never add facts that are not in it.
- {language_rule}
- Write for listening: short, clear sentences. No Markdown, no lists, no bullet symbols, \
no tables, no emoji, no LaTeX. Never mention pictures, diagrams or colours.
- Reply with ONE JSON object and nothing else."""

_LANGUAGE_RULES = {
    "my": (
        "Write everything in Burmese, in Myanmar Unicode (never Zawgyi). Write technical "
        "terms in Burmese script, the way they are said aloud in Myanmar classrooms. You may "
        "add the English term in brackets once."
    ),
    "en": "Write everything in simple, clear English.",
}

_USER = """\
Textbook: {title}
Chapter: {chapter}
Pages: {pages}

TEXT:
{text}

Return a JSON object exactly like this:
{{"summary": "...", "questions": [{{"question": "...", "options": ["...", "...", "...", \
"..."], "answer": 1, "explanation": "..."}}]}}

summary: 5 to 8 short sentences that explain the main points of this text, in a friendly \
spoken style. Do not start with "This text" or "This section".
questions: exactly {count} multiple-choice questions that can be answered from this text.
- Each has exactly 4 options and exactly one correct option.
- Wrong options must be believable but clearly wrong according to the text.
- Never use "all of the above" or "none of the above".
- Write options without letters or numbers in front.
- answer: the number (1 to 4) of the correct option.
- explanation: one or two sentences saying why the answer is right, using the text."""


def build_study_messages(
    *, title: str, chapter: str | None, pages: str, text: str, language: str
) -> tuple[str, str]:
    """(system prompt, user prompt) for one part."""
    system = _SYSTEM.format(language_rule=_LANGUAGE_RULES.get(language, _LANGUAGE_RULES["en"]))
    user = _USER.format(
        title=title,
        chapter=chapter or "-",
        pages=pages or "-",
        text=text,
        count=QUESTIONS_PER_PART,
    )
    return system, user
