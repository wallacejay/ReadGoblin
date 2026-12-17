"""Exponents, scientific notation, limits and subscripts are spoken, never dropped or left raw."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("x^2 dx", "en", "x squared dx"),
        ("the area is x^2 here", "es", "the area is x al cuadrado here"),
        ("x^n + y^n = z^n has", "en", "x to the n + y to the n = z to the n has"),
        ("x^n + y^n = z^n tiene", "es", "x a la n + y a la n = z a la n tiene"),
        ("GeV/c^2 mass", "en", "GeV/c squared mass"),
        ("mass 125 GeV/c² and", "en", "mass 125 GeV/c squared and"),
        ("10^{-3} s", "en", "10 to the minus 3 seconds"),
        ("10^5 cells", "en", "10 to the 5 cells"),
        ("e^{-x} decays", "en", "e to the minus x decays"),
        ("Hz^{-1/2} noise", "en", "Hz to the minus 1/2 noise"),
        ("R² = 0.87 and s⁻¹ and m³", "en", "R squared = 0.87 and s to the minus 1 and m cubed"),
    ],
)
def test_powers_are_spoken(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("1.0 × 10−21 here", "en", "1.0 times 10 to the minus 21 here"),
        ("1.0 × 10−21 aquí", "es", "1.0 por 10 a la menos 21 aquí"),
        ("L = 139 fb−1 total", "en", "L = 139 fb to the minus 1 total"),
    ],
)
def test_flattened_superscripts_from_pdfs(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        (
            "Σ_{n=1}^{∞} 1/n^2 = π^2/6",
            "en",
            "sum from n equals 1 to infinity of 1/n squared = pi squared/6",
        ),
        (
            "Σ_{n=1}^{∞} 1/n^2 = π^2/6",
            "es",
            "suma desde n igual a 1 hasta infinito de 1/n al cuadrado = pi al cuadrado/6",
        ),
        ("∫_0^1 x^2 dx = 1/3", "en", "integral from 0 to 1 of x squared dx = 1/3"),
        ("∫_0^1 x^2 dx = 1/3", "es", "integral desde 0 hasta 1 de x al cuadrado dx = 1/3"),
    ],
)
def test_sum_and_integral_limits(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a_i and b_{ij} and x_1", "a i and b ij and x 1"),
        ("m_H = 125 GeV", "m H = 125 gigaelectronvolts"),
    ],
)
def test_plain_subscripts_have_no_underscores_or_braces(text, expected):
    assert sanitize_for_tts(text, lang="en") == expected


def test_subscript_h_is_not_a_hamiltonian():
    assert "Hamiltonian" not in sanitize_for_tts("m_H = 125 GeV", lang="en")


def test_footnote_superscripts_are_not_exponents():
    assert sanitize_for_tts("regulated¹ and word⁴", lang="en") == "regulated and word4"


def test_operator_hats_and_daggers_still_work():
    assert sanitize_for_tts("n^ is the number operator", lang="en") == "n is the number operator"
    assert sanitize_for_tts("a^† a", lang="en") == "a dagger a"
    assert sanitize_for_tts("H_0 = ħω a^† a", lang="en") == "Hamiltonian H zero = h-bar omega a dagger a"
