"""Tests for the language registry (``readgoblin.text.languages``) and its use by the language detector."""

import sys
import types

import pytest

from readgoblin.text import languages
from readgoblin.text.language import HeuristicDetector
from readgoblin.text.languages import (
    LANGUAGES,
    TRANSLATION_PAIRS,
    SupportedLanguage,
    default_translation_direction,
    get_language,
    is_supported,
    normalize_code,
    supported_codes,
    uses_generic_sanitizer,
)


def test_registry_lists_english_then_spanish_first():
    assert supported_codes()[:2] == ["en", "es"]  # display order: English, then Spanish, then the rest
    assert supported_codes() == list(LANGUAGES)
    assert LANGUAGES["en"].name == "English"
    assert LANGUAGES["es"].name == "Spanish"


def test_builtin_languages_have_full_support():
    for code in ("en", "es"):
        assert LANGUAGES[code].has_rules
        assert LANGUAGES[code].has_sanitizer


@pytest.mark.parametrize(
    "raw, expected",
    [("en", "en"), ("EN", "en"), ("en-US", "en"), ("es_MX", "es"), ("  fr  ", "fr"), ("", ""), (None, "")],
)
def test_normalize_code(raw, expected):
    assert normalize_code(raw) == expected


@pytest.mark.parametrize("code", ["en", "EN", "es", "es-MX", "en_US"])
def test_registered_codes_are_supported(code):
    assert is_supported(code)
    assert get_language(code) is not None


@pytest.mark.parametrize("code", ["ja", "", None, "all", "english"])
def test_unregistered_codes_are_not_supported(code):
    assert not is_supported(code)
    assert get_language(code) is None


@pytest.mark.parametrize("code", ["en", "es", "EN", "es-MX", "en-US", None, "", "all", "auto", "english", "es_419"])
def test_legacy_values_keep_the_language_specific_sanitizer(code):
    assert not uses_generic_sanitizer(code)


@pytest.mark.parametrize("code", ["fr", "FR", "de", "it", "pt", "pt-BR", "ja"])
def test_codes_without_a_dedicated_sanitizer_use_the_generic_one(code):
    assert uses_generic_sanitizer(code)


def test_registered_language_without_sanitizer_uses_the_generic_one(monkeypatch):
    monkeypatch.setitem(LANGUAGES, "fr", SupportedLanguage("fr", "French"))
    assert is_supported("fr")
    assert uses_generic_sanitizer("fr")
    monkeypatch.setitem(LANGUAGES, "fr", SupportedLanguage("fr", "French", has_rules=True, has_sanitizer=True))
    assert not uses_generic_sanitizer("fr")


def test_translation_pairs_reference_registered_languages():
    for pair in TRANSLATION_PAIRS:
        assert pair.from_code in LANGUAGES
        assert pair.to_code in LANGUAGES
        assert pair.from_code != pair.to_code


def test_spanish_translation_catalog_entries():
    """The EN <-> ES rows keep their titles, package names and descriptions."""
    entries = [pair.as_catalog_entry() for pair in TRANSLATION_PAIRS]
    assert [e for e in entries if e["from_code"] in ("en", "es") and e["to_code"] in ("en", "es")] == [
        {
            "from_code": "en",
            "to_code": "es",
            "title": "English → Spanish (EN → ES)",
            "package_name": "translate-en_es",
            "default_version": "1.0",
            "size": "~88 MB",
            "description": "Translates English documents into fluent Spanish.",
        },
        {
            "from_code": "es",
            "to_code": "en",
            "title": "Spanish → English (ES → EN)",
            "package_name": "translate-es_en",
            "default_version": "1.9",
            "size": "~285 MB",
            "description": "Translates Spanish documents into fluent English.",
        },
    ]


@pytest.mark.parametrize("code", ["de", "it", "pt"])
def test_german_italian_portuguese_are_registered_with_pairs_and_a_starter_voice(code):
    from readgoblin.text.languages import get_translation_pair

    lang = LANGUAGES[code]
    assert not lang.has_rules and not lang.has_sanitizer
    assert lang.starter_voice_id and lang.starter_voice_label
    assert get_translation_pair("en", code).package_name == f"translate-en_{code}"
    assert get_translation_pair(code, "en").package_name == f"translate-{code}_en"
    assert get_translation_pair(code, "en").size.startswith("~")  # surveyed from the Argos download


def test_french_pairs_are_registered_in_both_directions():
    entries = {(e["from_code"], e["to_code"]): e for e in (p.as_catalog_entry() for p in TRANSLATION_PAIRS)}
    assert entries[("en", "fr")]["package_name"] == "translate-en_fr"
    assert entries[("fr", "en")]["package_name"] == "translate-fr_en"
    assert entries[("en", "fr")]["title"] == "English → French (EN → FR)"
    assert entries[("en", "fr")]["size"] == "~65 MB"


def test_every_registered_starter_voice_exists_in_the_catalog():
    from readgoblin.speech.voice_catalog import DEFAULT_VOICE_CATALOG

    by_id = {v.id: v for v in DEFAULT_VOICE_CATALOG}
    for code, language in LANGUAGES.items():
        assert language.starter_voice_id in by_id, code
        assert by_id[language.starter_voice_id].language == code


def test_french_is_read_with_the_neutral_sanitizer_until_it_has_its_own():
    assert LANGUAGES["fr"].has_sanitizer is False
    assert uses_generic_sanitizer("fr") is True


def test_registry_module_has_no_qt_dependency():
    assert "PySide6" not in vars(languages)


# --- HeuristicDetector -----------------------------------------------------------------------------


@pytest.fixture
def fake_langdetect(monkeypatch):
    """Replace ``langdetect`` with a deterministic stub; the returned list sets what it answers."""
    answers: list[str] = ["en"]
    module = types.ModuleType("langdetect")
    module.detect = lambda text: answers[0]
    module.DetectorFactory = types.SimpleNamespace(seed=0)
    monkeypatch.setitem(sys.modules, "langdetect", module)
    return answers


@pytest.mark.parametrize("code", ["en", "es"])
def test_detector_returns_registered_codes(fake_langdetect, code):
    fake_langdetect[0] = code
    assert HeuristicDetector().detect("Some sample text that is long enough.") == code


def test_detector_ignores_unregistered_codes_and_falls_back_to_the_heuristic(fake_langdetect):
    fake_langdetect[0] = "ja"
    assert HeuristicDetector().detect("the cat and the dog") == "en"
    assert HeuristicDetector().detect("el gato y la casa del perro") == "es"


def test_detector_returns_a_newly_registered_language(fake_langdetect, monkeypatch):
    fake_langdetect[0] = "fr"
    monkeypatch.setitem(LANGUAGES, "fr", SupportedLanguage("fr", "French"))
    assert HeuristicDetector().detect("Le chat est sur la table.") == "fr"


def test_detector_votes_on_long_documents_with_registered_languages(fake_langdetect, monkeypatch):
    fake_langdetect[0] = "fr"
    monkeypatch.setitem(LANGUAGES, "fr", SupportedLanguage("fr", "French"))
    assert HeuristicDetector().detect("Le chat est sur la table. " * 800) == "fr"


def test_detector_empty_input_is_undetermined(fake_langdetect):
    assert HeuristicDetector().detect("") is None
    assert HeuristicDetector().detect("   ") is None

@pytest.mark.parametrize(
    ("doc_lang", "secondary", "expected"),
    [
        ("en", "es", ("en", "es")),
        ("es", "es", ("es", "en")),
        ("es-MX", None, ("es", "en")),
        ("fr", "es", ("fr", "en")),
        ("FR", "fr", ("fr", "en")),
        ("en", "fr", ("en", "fr")),
        ("en", None, ("en", "es")),  # no secondary, nothing installed: first registered English target
        ("en", "en", ("en", "es")),
        ("en", "ja", ("en", "es")),  # secondary without a pair, nothing installed: same fallback
        ("de", "fr", ("de", "en")),
        ("ja", "fr", ("en", "fr")),  # unpaired document language is treated like English
        (None, "es", ("en", "es")),
        ("", None, ("en", "es")),
    ],
)
def test_default_translation_direction(doc_lang, secondary, expected):
    assert default_translation_direction(doc_lang, secondary) == expected


@pytest.mark.parametrize(
    ("secondary", "installed", "expected_target"),
    [
        (None, ["fr"], "fr"),  # no secondary language: the first installed English model wins
        (None, ["xx", "it", "de"], "it"),  # unknown codes are ignored
        ("ja", ["de"], "de"),  # a secondary language without a pair falls back to the installed model
        ("fr", ["de"], "fr"),  # a usable secondary language always wins
        (None, [], "es"),  # nothing installed: the first registered English target
    ],
)
def test_default_translation_direction_prefers_installed_models(secondary, installed, expected_target):
    assert default_translation_direction("en", secondary, installed) == ("en", expected_target)


def test_installed_pairs_and_english_targets_follow_the_installed_packages():
    from readgoblin.text.languages import english_targets, installed_pairs

    installed = {("en", "fr"), ("fr", "en"), ("es", "en"), ("en", "xx"), ("xx", "en")}
    assert [(p.from_code, p.to_code) for p in installed_pairs(installed)] == [("es", "en"), ("en", "fr"), ("fr", "en")]
    assert [lang.code for lang in english_targets(installed)] == ["fr"]
    assert installed_pairs([]) == [] and english_targets([]) == []
    assert [lang.code for lang in english_targets([("EN", "ES"), ("en", "de")])] == ["es", "de"]


@pytest.mark.parametrize(
    ("candidates", "expected"),
    [
        (("fr", "de", "it"), "fr"),  # the voice's language decides
        ((None, "de", "it"), "de"),  # a voice without a language: the voice filter
        (("", "all", "pt"), "pt"),  # 'all' is not a language: the document's
        (("nl", "de"), "nl"),  # an unregistered voice language keeps its code (neutral sanitizer)
        ((None, None, None), "en"),  # nothing known: English, never Spanish
        (("all",), "en"),
    ],
)
def test_speech_language_picks_the_first_known_language_and_falls_back_to_english(candidates, expected):
    assert languages.speech_language(*candidates) == expected
