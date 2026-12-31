"""El manual: al día, completo e igual en los tres idiomas."""
import re
import sys

import pytest

import pfm
from pfm.core.paths import PROGRAM, manual_path
from pfm.i18n import LANGUAGES

sys.path.insert(0, str(PROGRAM / "docs" / "manual"))
import generar  # noqa: E402

FOLDER = PROGRAM / "docs" / "manual"


@pytest.mark.parametrize("language", LANGUAGES)
def test_generated_files_are_up_to_date(language):
    assert manual_path(language).read_text("utf-8") == generar.page(language), "Ejecuta docs/manual/generar.py"
    text = (FOLDER / f"{language}.md").read_text("utf-8")
    assert text == generar.readable(language) and "[[" not in text and pfm.__version__ in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_picture_exists_and_is_used(language):
    used = re.findall(r"\]\(img/(\w+)/([\w-]+\.png)\)", (FOLDER / f"{language}.md").read_text("utf-8"))
    assert {folder for folder, _ in used} == {language}
    assert {name for _, name in used} == {p.name for p in (FOLDER / "img" / language).glob("*.png")}


def test_same_structure_in_every_language():
    def outline(language):
        source = (FOLDER / "fuente" / f"{language}.md").read_text("utf-8")
        marks = re.findall(r"^#+ (?:\d+\.)?|^\d+\. |^- |^\||\[\[[\w.]+\]\]|/[\w-]+\.png", source, re.M)
        return sorted(marks), re.findall(r"^#+|/[\w-]+\.png", source, re.M)
    assert outline("es") == outline("en") == outline("zh")
