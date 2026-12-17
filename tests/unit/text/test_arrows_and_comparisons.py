"""Arrows read as "to", comparisons as "less/greater than", and a spaced minus stays a minus."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Let f: X → Y be a map", "en", "Let f from X to Y be a map"),
        ("Sea f: X → Y una función", "es", "Sea f de X en Y una función"),
        ("then A → B and x → 0 as t → ∞", "en", "then A to B and x tends to 0 as t tends to infinity"),
        ("si x → 0", "es", "si x tiende a 0"),
        ("n → ∞", "es", "n tiende a infinito"),
        ("x ↦ x^2", "en", "x maps to x squared"),
    ],
)
def test_arrows(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A ⇒ B and A ⇔ B and A ↔ B", "A implies B and A is equivalent to B and A if and only if B"),
    ],
)
def test_double_arrows_keep_their_meaning(text, expected):
    assert sanitize_for_tts(text, lang="en") == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("P < 0.001 and n > 5", "en", "P less than 0.001 and n greater than 5"),
        ("p < 0,001 y n > 5", "es", "p menor que 0,001 y n mayor que 5"),
        ("for ε > 0 there exists δ > 0", "en", "for epsilon greater than 0 there exists delta greater than 0"),
        ("5 < x < 10", "en", "5 less than x less than 10"),
        ("rate > 50% and <5%", "en", "rate greater than 50% and less than 5%"),
        ("1 > 0", "es", "1 mayor que 0"),
    ],
)
def test_comparisons(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("f(x) − f(y) < ε", "f(x) minus f(y) less than epsilon"),
        ("f(x) − f(y) = 0 and g(a) - h(b)", "f(x) minus f(y) = 0 and g(a) minus h(b)"),
        ("(a + b) − (c + d)", "(a + b) minus (c + d)"),
    ],
)
def test_subtraction_between_brackets_is_not_a_pause(text, expected):
    assert sanitize_for_tts(text, lang="en") == expected


def test_narrative_dash_is_still_a_pause():
    assert sanitize_for_tts("The result - surprisingly - held.", lang="en") == "The result, surprisingly, held."
