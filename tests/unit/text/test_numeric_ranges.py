"""Numeric ranges are read as "A to B" ("A a B"), never as a subtraction."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("see refs 25–27 here", "en", "see references 25 to 27 here"),
        ("CI 95%: 3.9–4.5", "en", "CI 95%: 3.9 to 4.5"),
        ("a dose of 10–20 mg", "en", "a dose of 10 to 20 milligrams"),
        ("between 12,000–15,000 cells", "en", "between 12,000 to 15,000 cells"),
        ("see pp. 45-47 now", "en", "see pages 45 to 47 now"),
        ("in the years 1990-1995 we", "en", "in the years 1990 to 1995 we"),
        ("Nature 521, 436–444 (2015).", "en", "Nature 521, 436 to 444 (2015)."),
        ("IC 95 %: 3,9–4,5", "es", "IC 95 %: 3,9 a 4,5"),
        ("véase pp. 45-47 ya", "es", "véase páginas 45 a 47 ya"),
        ("de 1547-1616 fue", "es", "de 1547 a 1616 fue"),
        ("Rev. Mex. Fís. 61, 123–130 (2015).", "es", "Rev. Mex. Fís. 61, 123 a 130 (2015)."),
    ],
)
def test_ranges_are_read_as_to(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("the effect is robust (Smith, 2019) [12, 15–18].", "en", "the effect is robust (Smith, 2019)."),
        ("el efecto (García, 2019) [12, 15–18].", "es", "el efecto (García, 2019)."),
    ],
)
def test_bracketed_citation_with_range_is_dropped_after_a_parenthesis(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("x − y = 3", "en", "x minus y = 3"),
        ("500 - 200 = 300", "en", "500 minus 200 = 300"),
        ("x − y = 3", "es", "x menos y = 3"),
    ],
)
def test_real_subtraction_is_still_a_subtraction(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


def test_citation_glued_to_a_word_is_not_read_as_a_range():
    """A superscript citation such as 'word3–5' is not a range: it is dropped, never read as '3 to 5'."""
    assert sanitize_for_tts("word3–5 here", lang="en") == "word here"


def test_abbreviated_year_ranges_are_read_as_years():
    assert sanitize_for_tts("trabajos de Rábi de 1936-37 y 2015–18.", lang="es") == (
        "trabajos de Rábi de 1936 a 1937 y 2015 a 2018."
    )
    assert sanitize_for_tts("Rabi in 1936-37 and 2015–18.", lang="en") == "Rabi in 1936 to 1937 and 2015 to 2018."


def test_year_with_two_digit_non_range_is_untouched():
    assert sanitize_for_tts("In 1990-12-05 it ended; 1990-85 stays.", lang="en") == (
        "In December 5, 1990 it ended; 1990 minus 85 stays."
    )
