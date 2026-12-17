"""The per-language symbol lexicons: lookup and the en/es tables kept under their historical names."""
import pytest

from readgoblin.speech.sanitize import tables
from readgoblin.speech.sanitize.lexicon import LEXICONS, lexicon_for


@pytest.mark.parametrize(("code", "expected"), [("en", "en"), ("en-US", "en"), ("es_MX", "es"), ("ES", "es")])
def test_lexicon_lookup_ignores_region_and_case(code, expected):
    assert lexicon_for(code) is LEXICONS[expected]


@pytest.mark.parametrize("code", ["", None, "xx", "zh"])
def test_languages_without_a_lexicon_get_none(code):
    assert lexicon_for(code) is None


def test_english_and_spanish_lexicons_hold_the_historical_tables():
    assert LEXICONS["en"].greek == tuple(tables._GREEK_REPLACEMENTS_EN)
    assert LEXICONS["en"].math == tuple(tables._MATH_REPLACEMENTS_EN)
    assert LEXICONS["es"].greek == tuple(tables._GREEK_REPLACEMENTS_ES)
    assert LEXICONS["es"].math == tuple(tables._MATH_REPLACEMENTS_ES)


@pytest.mark.parametrize("lexicon", list(LEXICONS.values()), ids=list(LEXICONS))
def test_every_symbol_has_a_single_non_empty_spoken_form(lexicon):
    for table in (lexicon.greek, lexicon.math):
        symbols = [symbol for symbol, _ in table]
        assert len(symbols) == len(set(symbols))
        assert all(words.strip() for _, words in table)
