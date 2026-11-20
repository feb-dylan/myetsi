import pytest

from app.core.curriculum import SUBJECTS
from app.services.tutor_prompts import build_system_prompt
from scripts.evaluate_llm import format_issues, myanmar_ratio


@pytest.mark.parametrize("subject", list(SUBJECTS))
def test_prompt_names_grade_and_subject(subject):
    prompt = build_system_prompt(12, subject)
    assert "Grade 12" in prompt
    assert SUBJECTS[subject].name_en in prompt
    assert SUBJECTS[subject].name_my in prompt


def test_prompt_contains_honesty_and_listening_rules():
    prompt = build_system_prompt(12, "biology")
    assert "do NOT have access to any textbook" in prompt
    assert "Burmese" in prompt
    assert "Markdown" in prompt
    assert "{" not in prompt  # every placeholder filled


def test_myanmar_ratio():
    assert myanmar_ratio("အလင်းဓာတ်") == 1.0
    assert myanmar_ratio("hello") == 0.0
    assert 0 < myanmar_ratio("DNA ဆိုတာ") < 1
    assert myanmar_ratio("123 !") == 0.0


@pytest.mark.parametrize(
    ("text", "issue"),
    [
        ("## ခေါင်းစဉ်", "markdown-heading"),
        ("**အရေးကြီး**", "bold/italic"),
        ("- ပထမ\n- ဒုတိယ", "bullet"),
        ("| a | b |", "table"),
        ("$x^2$", "latex"),
        ("ကောင်းတယ် 😀", "emoji"),
    ],
)
def test_format_issues_detected(text, issue):
    assert issue in format_issues(text)


def test_plain_spoken_answer_has_no_issues():
    assert format_issues("ပထမ၊ ၁၀ ကို ၂ နဲ့ စားပါ။ အဖြေက ၅ ဖြစ်ပါတယ်။") == []


def test_spoken_prompt_asks_to_recover_and_restate_the_question():
    typed = build_system_prompt(12, "biology")
    spoken = build_system_prompt(12, "biology", spoken=True)
    assert spoken.startswith(typed)
    assert "speech recognizer" in spoken
    assert "as you understood it" in spoken
    assert "say it again" in spoken
    assert "do NOT invent" in spoken
    assert "speech recognizer" not in typed
