"""Tests for the missing-voice alert decision."""

from __future__ import annotations

import pytest

from readgoblin.app import missing_voice as mv
from readgoblin.app.settings import app_settings
from readgoblin.speech.base import Voice


def _v(lang: str, *, available: bool = True) -> Voice:
    return Voice(id=f"v-{lang}", name=lang, language=lang, engine="piper", available=available)


@pytest.fixture(autouse=True)
def _clean():
    app_settings().remove(mv.SUPPRESS_KEY)
    yield
    app_settings().remove(mv.SUPPRESS_KEY)


def test_alert_is_on_by_default():
    assert mv.is_alert_suppressed() is False


def test_suppress_switch_round_trips():
    mv.set_alert_suppressed(True)
    assert mv.is_alert_suppressed() is True
    mv.set_alert_suppressed(False)
    assert mv.is_alert_suppressed() is False


@pytest.mark.parametrize(("stored", "expected"), [("true", True), ("True", True), ("1", True), ("false", False), ("0", False), ("", False)])
def test_ini_style_string_values_are_understood(stored, expected):
    app_settings().setValue(mv.SUPPRESS_KEY, stored)
    assert mv.is_alert_suppressed() is expected


def test_alert_when_no_voice_speaks_the_language():
    assert mv.should_alert("fr", [_v("en"), _v("es")]) is True


def test_no_alert_when_a_voice_exists_even_with_a_region_suffix():
    assert mv.should_alert("es", [_v("en"), _v("es_MX")]) is False
    assert mv.should_alert("es-ES", [_v("es")]) is False
    assert mv.should_alert("EN", [_v("en")]) is False


def test_unavailable_voices_do_not_count():
    assert mv.should_alert("es", [_v("es", available=False)]) is True
    assert mv.language_has_voice("es", [_v("es", available=False)]) is False


def test_no_voices_at_all_means_alert():
    assert mv.should_alert("en", []) is True


@pytest.mark.parametrize("language", [None, "", "all", "auto", "english", "x", "12", "es3"])
def test_values_that_are_not_language_codes_never_alert(language):
    assert mv.should_alert(language, []) is False


def test_suppressed_alert_never_fires():
    mv.set_alert_suppressed(True)
    assert mv.should_alert("fr", []) is False


def test_display_name_uses_the_registry_or_the_upper_case_code():
    assert mv.language_display_name("es") == "Spanish"
    assert mv.language_display_name("EN-us") == "English"
    assert mv.language_display_name("fr") == "French"
    assert mv.language_display_name("de") == "German"
    assert mv.language_display_name("ja") == "JA"
