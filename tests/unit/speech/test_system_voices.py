"""Tests for the System Voices provider: LCID mapping, user switches and delete protections."""

from __future__ import annotations

import json
import sys
import types

import pytest

from readgoblin.speech import system_voices as sv
from readgoblin.speech.base import Voice
from readgoblin.speech.voice_catalog import (
    SYSTEM_PROVIDER_ID,
    delete_provider,
    get_all_providers,
    get_deleted_providers,
    is_provider_enabled,
    restore_all_provider_defaults,
    uninstall_provider_voices,
)


def _v(vid: str, lang: str, *, available: bool = True, engine: str = "pyttsx3") -> Voice:
    return Voice(id=vid, name=vid, language=lang, engine=engine, available=available)


@pytest.fixture(autouse=True)
def _clean_switches():
    sv.reset_system_voice_switches()
    yield
    sv.reset_system_voice_switches()


# ---------------------------------------------------------------- LCID mapping


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("409", "en"),  # en-US
        ("809", "en"),  # en-GB
        ("40C", "fr"),  # fr-FR
        ("c0a", "es"),  # es-ES (modern sort), lower case
        ("80A", "es"),  # es-MX
        ("407", "de"),
        ("410", "it"),
        ("416", "pt"),  # pt-BR
        ("816", "pt"),  # pt-PT
        ("40C;9", "fr"),  # several identifiers: the first known one wins
        ("9;40C", "en"),
        ("  40C ; 9  ", "fr"),
        (0x40C, "fr"),
    ],
)
def test_lcid_maps_to_iso_code(value, expected):
    assert sv.lcid_to_language(value) == expected


@pytest.mark.parametrize("value", [None, "", "   ", ";", "zzz", "0", 0, -5, True, "FFF", "3FF"])
def test_lcid_unknown_or_malformed_returns_none(value):
    assert sv.lcid_to_language(value) is None


def test_lcid_skips_garbage_before_a_valid_identifier():
    assert sv.lcid_to_language("zzz;40C") == "fr"


# ---------------------------------------------------------------- switches


def test_defaults_leave_every_voice_untouched():
    voices = [_v("a", "en"), _v("b", "es"), _v("c", "fr")]
    assert sv.is_system_provider_enabled() is True
    assert sv.get_disabled_languages() == set()
    assert sv.filter_system_voices(voices) == voices


def test_master_switch_off_hides_everything_and_reuses_the_catalog_key():
    sv.set_system_provider_enabled(False)
    assert is_provider_enabled(SYSTEM_PROVIDER_ID) is False
    assert sv.filter_system_voices([_v("a", "en")]) == []
    sv.set_system_provider_enabled(True)
    assert len(sv.filter_system_voices([_v("a", "en")])) == 1


def test_per_language_switch_only_hides_that_language():
    voices = [_v("a", "en"), _v("b", "es"), _v("c", "es"), _v("d", "fr")]
    sv.set_language_enabled("ES", False)  # case-insensitive
    assert sv.is_language_enabled("es") is False
    assert sv.is_language_enabled("en") is True
    assert [v.id for v in sv.filter_system_voices(voices)] == ["a", "d"]
    sv.set_language_enabled("es", True)
    assert [v.id for v in sv.filter_system_voices(voices)] == ["a", "b", "c", "d"]


def test_disabled_languages_are_stored_as_a_sorted_json_list():
    from readgoblin.app.settings import app_settings

    sv.set_language_enabled("fr", False)
    sv.set_language_enabled("de", False)
    raw = app_settings().value(sv.DISABLED_LANGUAGES_KEY)
    assert json.loads(raw) == ["de", "fr"]


@pytest.mark.parametrize("garbage", ["not json", "{}", "null", 42, None])
def test_corrupt_stored_value_means_nothing_is_disabled(garbage):
    from readgoblin.app.settings import app_settings

    app_settings().setValue(sv.DISABLED_LANGUAGES_KEY, garbage)
    assert sv.get_disabled_languages() == set()


def test_blank_language_code_is_ignored():
    sv.set_language_enabled("  ", False)
    assert sv.get_disabled_languages() == set()


def test_reset_switches_on_provider_and_clears_languages():
    sv.set_system_provider_enabled(False)
    sv.set_language_enabled("es", False)
    sv.reset_system_voice_switches()
    assert sv.is_system_provider_enabled() is True
    assert sv.get_disabled_languages() == set()


# ---------------------------------------------------------------- last voice / replacement


def test_languages_left_without_voice_counts_only_what_would_be_lost():
    system = [_v("s_en", "en"), _v("s_es", "es"), _v("s_fr", "fr")]
    others = [_v("p_en", "en", engine="piper")]
    # en is covered by Piper; es and fr exist only as system voices.
    assert sv.languages_left_without_voice(system, others, ["en"]) == []
    assert sv.languages_left_without_voice(system, others, ["es", "fr"]) == ["es", "fr"]
    assert sv.languages_left_without_voice(system, others, ["en", "es", "fr"]) == ["es", "fr"]


def test_languages_left_without_voice_ignores_unavailable_voices_and_other_languages():
    system = [_v("s_fr", "fr"), _v("s_de", "de", available=False)]
    assert sv.languages_left_without_voice(system, [], ["de"]) == []
    assert sv.languages_left_without_voice(system, [], ["fr"]) == ["fr"]
    assert sv.languages_left_without_voice(system, [], ["xx"]) == []


def test_languages_of_lists_distinct_available_languages():
    voices = [_v("a", "EN"), _v("b", "en"), _v("c", "fr", available=False), _v("d", "es")]
    assert sv.languages_of(voices) == ["en", "es"]


def test_pick_replacement_prefers_same_language_and_never_the_active_voice():
    active = _v("a", "es")
    candidates = [_v("a", "es"), _v("b", "en"), _v("c", "es", available=False), _v("d", "es")]
    assert sv.pick_replacement_voice(active, candidates).id == "d"
    assert sv.pick_replacement_voice(active, [_v("a", "es")]) is None
    assert sv.pick_replacement_voice(None, candidates) is None


# ---------------------------------------------------------------- delete protections


def test_system_provider_is_not_deletable_nor_uninstallable(tmp_path):
    assert delete_provider(SYSTEM_PROVIDER_ID, tmp_path) == 0
    assert SYSTEM_PROVIDER_ID not in get_deleted_providers()
    assert uninstall_provider_voices(SYSTEM_PROVIDER_ID, tmp_path) == 0
    assert uninstall_provider_voices(SYSTEM_PROVIDER_ID.upper(), tmp_path) == 0


def test_a_tampered_deleted_list_cannot_hide_the_system_provider():
    from readgoblin.app.settings import app_settings

    app_settings().setValue("deleted_providers", json.dumps([SYSTEM_PROVIDER_ID, "piper"]))
    assert get_deleted_providers() == {"piper"}
    restore_all_provider_defaults()


def test_system_provider_is_not_a_catalog_provider():
    assert SYSTEM_PROVIDER_ID not in [p.id for p in get_all_providers()]


def test_restore_all_defaults_resets_the_system_switches():
    sv.set_system_provider_enabled(False)
    sv.set_language_enabled("es", False)
    restore_all_provider_defaults()
    assert sv.is_system_provider_enabled() is True
    assert sv.get_disabled_languages() == set()


# ---------------------------------------------------------------- engine integration


def _engine():
    from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine

    eng = Pyttsx3Engine.__new__(Pyttsx3Engine)  # skip pyttsx3 / audio initialisation
    eng._engine = None
    return eng


def test_engine_list_voices_applies_the_switches(monkeypatch):
    eng = _engine()
    installed = [_v("a", "en"), _v("b", "es"), _v("c", "fr")]
    monkeypatch.setattr(type(eng), "list_installed_voices", lambda self: list(installed))

    assert [v.id for v in eng.list_voices()] == ["a", "b", "c"]
    sv.set_language_enabled("fr", False)
    assert [v.id for v in eng.list_voices()] == ["a", "b"]
    assert eng.is_voice_available("fr") is False
    assert eng.is_voice_available("es") is True
    sv.set_system_provider_enabled(False)
    assert eng.list_voices() == []
    assert eng.is_voice_available("en") is False
    # The unfiltered inventory is still reachable for the Voice Manager.
    assert [v.id for v in eng.list_installed_voices()] == ["a", "b", "c"]


class _FakeToken:
    def __init__(self, tid: str, desc: str, language):
        self.Id = tid
        self._desc = desc
        self._language = language

    def GetDescription(self):
        return self._desc

    def GetAttribute(self, name):
        assert name == "Language"
        if isinstance(self._language, Exception):
            raise self._language
        return self._language


def _install_fake_sapi(monkeypatch, tokens):
    class _SpVoice:
        def GetVoices(self):
            return tokens

    client = types.ModuleType("win32com.client")
    client.Dispatch = lambda name: _SpVoice()
    pkg = types.ModuleType("win32com")
    pkg.client = client
    monkeypatch.setitem(sys.modules, "win32com", pkg)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    monkeypatch.setattr(sys, "platform", "win32")


def test_sapi_voices_take_their_language_from_the_token_attribute(monkeypatch):
    tokens = [
        _FakeToken("id-fr", "Microsoft Hortense Desktop", "40C"),
        _FakeToken("id-en", "Microsoft Zira Desktop", "409;9"),
        _FakeToken("id-es", "Microsoft Sabina Desktop", "80A"),
        # Names that used to be misread as Spanish ("helena") but are German by LCID.
        _FakeToken("id-de", "Microsoft Helena Desktop", "407"),
    ]
    _install_fake_sapi(monkeypatch, tokens)
    langs = {v.id: v.language for v in _engine().list_installed_voices()}
    assert langs == {"id-fr": "fr", "id-en": "en", "id-es": "es", "id-de": "de"}


def test_sapi_voice_without_a_usable_attribute_falls_back_to_name_markers(monkeypatch):
    tokens = [
        _FakeToken("id-1", "Microsoft Sabina Desktop - Spanish", None),
        _FakeToken("id-2", "Microsoft Zira Desktop", RuntimeError("no attribute")),
        _FakeToken("id-3", "Some Voice", "zzz"),
    ]
    _install_fake_sapi(monkeypatch, tokens)
    langs = {v.id: v.language for v in _engine().list_installed_voices()}
    assert langs == {"id-1": "es", "id-2": "en", "id-3": "en"}


def test_sapi_listing_respects_the_per_language_switch(monkeypatch):
    tokens = [_FakeToken("id-fr", "Hortense", "40C"), _FakeToken("id-en", "Zira", "409")]
    _install_fake_sapi(monkeypatch, tokens)
    sv.set_language_enabled("fr", False)
    eng = _engine()
    assert [v.id for v in eng.list_voices()] == ["id-en"]
    assert [v.id for v in eng.list_installed_voices()] == ["id-fr", "id-en"]
