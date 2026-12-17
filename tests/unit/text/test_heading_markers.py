"""Regression tests for false-positive section markers on the seek bar."""

from readgoblin.text.pipeline import HeadingClassifier

BODY = "Some long body paragraph of text that goes on for a while and ends here."


def _titles(*paragraphs: str) -> list[str]:
    return [title for _, title in HeadingClassifier().classify(list(paragraphs))]


def test_year_dated_line_is_not_a_chapter():
    assert _titles(BODY, "28 de julio de 2000", BODY) == []


def test_endnote_section_reference_is_not_a_heading():
    assert _titles(BODY, "Section 1.9 For more on the Helmholtz theorem, see", BODY) == []


def test_roman_numeral_after_figure_label_is_ignored():
    assert _titles(BODY, "Figure 5.3", "I", "Wire 1 I v F Wire 2", BODY) == []


def test_roman_numeral_after_toc_line_is_ignored():
    titles = _titles("1.5.2 The Delta Function. ix xi", "IV", "1.5.3 The Three-Dimensional Delta", BODY)
    assert "Chapter IV" not in titles


def test_real_chapters_still_detected():
    assert _titles(BODY, "Chapter 1", BODY, "Chapter 2", BODY) == ["Chapter 1", "Chapter 2"]


def test_solitary_roman_chapters_still_detected():
    body2 = "Another long paragraph of narrative text that continues for several words."
    assert _titles(BODY, "II", body2, "III", body2) == ["Chapter II", "Chapter III"]
