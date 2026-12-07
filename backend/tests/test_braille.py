"""Braille: Burmese (liblouis tables) and English (UEB grade 1), and the BRF file format."""

from pathlib import Path

import pytest
import yaml

from app.services.braille import (
    BrailleService,
    BurmeseBraille,
    english_ueb_g1,
    to_brf,
    unicode_to_brf,
    wrap_braille,
)

FIXTURES = Path(__file__).parent / "fixtures" / "braille"
SPEC = yaml.safe_load((FIXTURES / "my-g2.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def service():
    return BrailleService()


@pytest.mark.parametrize("case", range(len(SPEC["tests"])))
def test_burmese_contracted_matches_liblouis_reference(service, case):
    source, expected = SPEC["tests"][case]
    assert service.translate(source, "my", contracted=True) == expected


def test_burmese_uncontracted_letters_and_vowel_reordering(service):
    # က = 13, ေ is written BEFORE its consonant (rule from the table), ာ = 1.
    assert service.translate("က", "my") == "⠅"
    ke = service.translate("ကေ", "my")
    assert ke == service.translate("ေ", "my") + service.translate("က", "my")
    with_medial = service.translate("ကြေ", "my")
    assert with_medial.startswith(service.translate("ေ", "my"))


def test_burmese_digits_get_the_number_sign(service):
    assert service.translate("၃၈", "my").startswith("⠼")
    assert service.translate("၃၈", "my") == service.translate("38", "my")


def test_english_ueb_grade1():
    assert english_ueb_g1("Hello") == "⠠⠓⠑⠇⠇⠕"
    assert english_ueb_g1("DNA") == "⠠⠠⠙⠝⠁"
    assert english_ueb_g1("123") == "⠼⠁⠃⠉"
    assert english_ueb_g1("3a") == "⠼⠉⠰⠁"  # grade 1 indicator after a number
    assert english_ueb_g1("Yes, it is.") == "⠠⠽⠑⠎⠂ ⠊⠞ ⠊⠎⠲"


def test_brf_uses_north_american_ascii_braille():
    assert unicode_to_brf("⠠⠓⠑⠇⠇⠕") == ",HELLO"
    assert unicode_to_brf("⠼⠁⠃⠉") == "#ABC"


def test_wrapping_and_pages():
    braille = " ".join(["⠁⠃⠉"] * 30)  # 30 words of 3 cells
    lines = wrap_braille(braille, width=40)
    assert all(len(line) <= 40 for line in lines)
    brf = to_brf(braille, width=40, page_lines=2)
    assert "\f" in brf  # more than 2 lines -> a second page
    assert all(len(line) <= 40 for line in brf.replace("\f", "").splitlines())


def test_tables_are_shipped_with_the_app():
    engine = BurmeseBraille(Path(__file__).parent.parent / "app" / "data" / "braille")
    assert engine.table.chars  # loaded from the bundled table files
