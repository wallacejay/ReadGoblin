"""Tests for the secondary-language preference and its registry helpers."""

from __future__ import annotations

import pytest

from readgoblin.app import language_prefs as prefs
from readgoblin.app.settings import app_settings
from readgoblin.text import languages as langs


@pytest.fixture(autouse=True)
def _clean_pref():
    app_settings().remove(prefs.SECONDARY_LANGUAGE_KEY)
    yield
    app_settings().remove(prefs.SECONDARY_LANGUAGE_KEY)


@pytest.mark.parametrize(
    ("system", "expected"),
    [
        (["fr-FR", "fr"], "fr"),
        (["es-MX", "es", "en-US"], "es"),
        (["en-US", "es-MX"], None),  # English comes first: no secondary language
        (["ja-JP", "pt-BR"], "pt"),  # the first registered language decides
        (["ja-JP"], None),
        ([], None),
    ],
)
def test_unset_preference_follows_the_system_language(monkeypatch, system, expected):
    monkeypatch.setattr(prefs, "_system_ui_languages", lambda: system)
    assert prefs.get_secondary_language() == expected


def test_an_explicit_choice_wins_over_the_system_language(monkeypatch):
    monkeypatch.setattr(prefs, "_system_ui_languages", lambda: ["fr-FR"])
    prefs.set_secondary_language("de")
    assert prefs.get_secondary_language() == "de"
    prefs.set_secondary_language(None)
    assert prefs.get_secondary_language() is None


def test_explicit_no_secondary_language_is_remembered():
    prefs.set_secondary_language(None)
    assert app_settings().value(prefs.SECONDARY_LANGUAGE_KEY) == "none"
    assert prefs.get_secondary_language() is None


def test_choice_round_trips_and_is_normalised():
    prefs.set_secondary_language("ES")
    assert prefs.get_secondary_language() == "es"
    prefs.set_secondary_language("es-MX")
    assert prefs.get_secondary_language() == "es"


@pytest.mark.parametrize("bad", ["en", "xx", "zzzz", "all", ""])
def test_setting_english_or_an_unknown_language_stores_none(bad):
    prefs.set_secondary_language(bad)
    assert prefs.get_secondary_language() is None


@pytest.mark.parametrize("stored", ["xx", "en", "garbage-value"])
def test_a_stored_code_that_is_no_longer_valid_counts_as_none(stored):
    app_settings().setValue(prefs.SECONDARY_LANGUAGE_KEY, stored)
    assert prefs.get_secondary_language() is None


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_stored_value_behaves_like_unset(blank, monkeypatch):
    monkeypatch.setattr(prefs, "_system_ui_languages", lambda: ["it-IT"])
    app_settings().setValue(prefs.SECONDARY_LANGUAGE_KEY, blank)
    assert prefs.get_secondary_language() == "it"


def test_registry_recommends_a_starter_voice_for_every_setup_language():
    assert langs.LANGUAGES["en"].starter_voice_id == "en_US-ljspeech-medium"
    assert langs.LANGUAGES["es"].starter_voice_id == "es_MX-claude-high"
    assert langs.LANGUAGES["en"].starter_voice_label == "LJSpeech Medium"


def test_get_translation_pair_finds_registered_directions_only():
    assert langs.get_translation_pair("en", "es").package_name == "translate-en_es"
    assert langs.get_translation_pair("ES", "en-US").package_name == "translate-es_en"
    assert langs.get_translation_pair("en", "fr").package_name == "translate-en_fr"
    assert langs.get_translation_pair("fr", "en").package_name == "translate-fr_en"
    assert langs.get_translation_pair("en", "ja") is None
    assert langs.get_translation_pair(None, "en") is None


def test_secondary_choices_exclude_the_primary_language_and_unpaired_languages():
    codes = [lang.code for lang in langs.secondary_language_choices("en")]
    assert codes[0] == "es"  # registry order: the original secondary language stays first
    assert "en" not in codes
    assert all(langs.get_translation_pair("en", c) or langs.get_translation_pair(c, "en") for c in codes)
    assert [lang.code for lang in langs.secondary_language_choices("EN-us")] == codes
