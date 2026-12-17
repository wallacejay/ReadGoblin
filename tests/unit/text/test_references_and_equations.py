"""Bracketed citations are not commutators, and Eq./Ref. labels keep their object and parentheses."""
import pytest

from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("cf. [Burnside 1911, p. 45]", "en", "compare [Burnside 1911, page 45]"),
        ("see [Smith, 2019] and [Lee et al., 2020, p. 3]", "en", "see [Smith, 2019] and [Lee and others, 2020, page 3]"),
        ("véase [García 1990, pp. 3-5]", "es", "véase [García 1990, páginas 3 a 5]"),
        ("[Fig. 2, Table 1]", "en", "[figure 2, Table 1]"),
    ],
)
def test_author_year_brackets_are_not_commutators(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[A, B] = i C and {A, B} = 0", "commutator of A and B = i C and anticommutator of A and B = 0"),
        ("[x, p] = iħ", "commutator of x and p = i h-bar"),
        ("[a, a†] = 1", "commutator of a and a dagger = 1"),
    ],
)
def test_real_commutators_are_still_read(text, expected):
    assert sanitize_for_tts(text, lang="en") == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("Eq. (3.2) implies and Eqs. (3.2)–(3.4) and Eq. 5", "en", "equation 3.2 implies and equations 3.2 to 3.4 and equation 5"),
        ("as shown in Eq. (12), where", "en", "as shown in equation 12, where"),
        ("(Eq. 3) and equation (4)", "en", "(equation 3) and equation (4)"),
        ("Ec. (3.2) implica", "es", "ecuación 3.2 implica"),
        ("Ecs. (3.2)–(3.4) valen", "es", "ecuaciones 3.2 a 3.4 valen"),
    ],
)
def test_equation_references(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("see Ref. [3] and Refs. [4, 5]", "en", "see reference 3 and references 4, 5"),
        ("en la Ref. [3], p. ej. algo", "es", "en la referencia 3, por ejemplo, algo"),
    ],
)
def test_reference_labels_keep_their_number(text, lang, expected):
    assert sanitize_for_tts(text, lang=lang) == expected


@pytest.mark.parametrize("lang", ["en", "es"])
def test_numeric_citations_with_semicolons_are_dropped(lang):
    assert sanitize_for_tts("the effect holds [12; 15] today", lang=lang) == "the effect holds today"
