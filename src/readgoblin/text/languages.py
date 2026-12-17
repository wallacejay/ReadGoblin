"""Registry of the languages ReadGoblin knows about.

Purpose:
    Single source of truth for which languages exist, how deeply each one is supported, and which
    offline translation pairs are available. UI lists (language selector, translation manager),
    language detection and the speech sanitizer all read from here instead of hard-coding
    ``("en", "es")``.

Support levels (per language):
    ``has_rules``: a module in ``text/rules/`` holds language-specific text normalization rules.
    ``has_sanitizer``: ``speech/sanitize`` has full language-specific verbalization (numbers, ordinals,
    abbreviations, symbols). Languages without it are read with the language-neutral sanitizer.

Adding a language means adding one entry to ``LANGUAGES`` (and its translation pairs to
``TRANSLATION_PAIRS``); no other list has to be edited.

This module must stay free of Qt and of any import from the rest of ``readgoblin``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class SupportedLanguage:
    """One language known to the application.

    Attributes:
        code: ISO 639-1 code in lower case ('en', 'es', 'fr').
        name: English display name ('English', 'Spanish').
        has_rules: True when ``text/rules/`` has language-specific normalization rules.
        has_sanitizer: True when ``speech/sanitize`` has full language-specific verbalization.
        starter_voice_id: Catalog id of the voice the first-run setup recommends ('' = none).
        starter_voice_label: Short label of that voice for the setup checklist.
    """

    code: str
    name: str
    has_rules: bool = False
    has_sanitizer: bool = False
    starter_voice_id: str = ""
    starter_voice_label: str = ""


@dataclass(frozen=True)
class TranslationPair:
    """An offline Argos translation package between two registered languages."""

    from_code: str
    to_code: str
    package_name: str
    default_version: str
    size: str

    def as_catalog_entry(self) -> dict[str, str]:
        """Return the dictionary shape the Translation Manager table consumes."""
        src = LANGUAGES[self.from_code]
        dst = LANGUAGES[self.to_code]
        return {
            "from_code": self.from_code,
            "to_code": self.to_code,
            "title": f"{src.name} → {dst.name} ({src.code.upper()} → {dst.code.upper()})",
            "package_name": self.package_name,
            "default_version": self.default_version,
            "size": self.size,
            "description": f"Translates {src.name} documents into fluent {dst.name}.",
        }


# The one voice shipped inside the portable build (also PORTABLE_VOICES in ReadGoblin.spec and the release
# workflow). LJSpeech is trained from scratch on public-domain recordings (see speech/voice_licenses.py).
BUNDLED_VOICE_ID = "en_US-ljspeech-medium"

# Insertion order is the order shown in the UI (English first).
LANGUAGES: dict[str, SupportedLanguage] = {
    "en": SupportedLanguage(
        "en", "English", has_rules=True, has_sanitizer=True,
        starter_voice_id=BUNDLED_VOICE_ID, starter_voice_label="LJSpeech Medium",
    ),
    "es": SupportedLanguage(
        "es", "Spanish", has_rules=True, has_sanitizer=True,
        starter_voice_id="es_MX-claude-high", starter_voice_label="Claude High",
    ),
    # No fr rules module and no dedicated sanitizer yet: French is read with the language-neutral path.
    "fr": SupportedLanguage(
        "fr", "French",
        starter_voice_id="fr_FR-tom-medium", starter_voice_label="Tom Medium",
    ),
    # German, Italian and Portuguese: no rules module and no dedicated sanitizer, language-neutral path.
    "de": SupportedLanguage(
        "de", "German",
        starter_voice_id="de_DE-ramona-low", starter_voice_label="Ramona Low",
    ),
    "it": SupportedLanguage(
        "it", "Italian",
        starter_voice_id="it_IT-riccardo-x_low", starter_voice_label="Riccardo X-Low",
    ),
    "pt": SupportedLanguage(
        "pt", "Portuguese",
        starter_voice_id="pt_BR-edresson-low", starter_voice_label="Edresson Low",
    ),
}

TRANSLATION_PAIRS: tuple[TranslationPair, ...] = (
    # Versions come from the Argos package index and sizes from the download's Content-Length
    # (surveyed 2026-11-15 with a read-only script); the table shows the installed version once a
    # package is installed, so a newer release in the index only makes these values a little stale.
    TranslationPair("en", "es", "translate-en_es", "1.0", "~88 MB"),
    TranslationPair("es", "en", "translate-es_en", "1.9", "~285 MB"),
    TranslationPair("en", "fr", "translate-en_fr", "1.9", "~65 MB"),
    TranslationPair("fr", "en", "translate-fr_en", "1.9", "~67 MB"),
    TranslationPair("en", "de", "translate-en_de", "1.3", "~151 MB"),
    TranslationPair("de", "en", "translate-de_en", "1.3", "~151 MB"),
    TranslationPair("en", "it", "translate-en_it", "1.0", "~88 MB"),
    TranslationPair("it", "en", "translate-it_en", "1.0", "~87 MB"),
    TranslationPair("en", "pt", "translate-en_pt", "1.9", "~66 MB"),
    TranslationPair("pt", "en", "translate-pt_en", "1.9", "~69 MB"),
)


def normalize_code(code: str | None) -> str:
    """Reduce a language tag to its lower-case primary subtag ('en-US' -> 'en', 'ES_mx' -> 'es').

    Returns '' for None or empty input.
    """
    if not code:
        return ""
    return str(code).strip().lower().replace("_", "-").split("-", 1)[0]


def get_language(code: str | None) -> SupportedLanguage | None:
    """Return the registered language for ``code`` (region suffixes ignored), or None."""
    return LANGUAGES.get(normalize_code(code))


def is_supported(code: str | None) -> bool:
    """True when ``code`` (region suffixes ignored) is a registered language."""
    return get_language(code) is not None


def supported_codes() -> list[str]:
    """Registered language codes in display order."""
    return list(LANGUAGES)


def get_translation_pair(from_code: str | None, to_code: str | None) -> TranslationPair | None:
    """Return the registered translation pair ``from_code -> to_code``, or None."""
    src, dst = normalize_code(from_code), normalize_code(to_code)
    for pair in TRANSLATION_PAIRS:
        if pair.from_code == src and pair.to_code == dst:
            return pair
    return None


def installed_pairs(installed: Iterable[tuple[str, str]]) -> list[TranslationPair]:
    """Registered pairs whose package is installed, in registry order.

    ``installed`` holds ``(from_code, to_code)`` tuples (what Argos reports); anything the registry
    does not know is ignored.
    """
    have = {(normalize_code(f), normalize_code(t)) for f, t in installed}
    return [pair for pair in TRANSLATION_PAIRS if (pair.from_code, pair.to_code) in have]


def english_targets(installed: Iterable[tuple[str, str]]) -> list[SupportedLanguage]:
    """Languages an English document can be translated into with the installed packages."""
    return [LANGUAGES[pair.to_code] for pair in installed_pairs(installed) if pair.from_code == "en"]


def secondary_language_choices(primary: str = "en") -> list[SupportedLanguage]:
    """Languages that can be offered as the optional secondary language next to ``primary``.

    A language qualifies when a translation pair exists in at least one direction between it and
    the primary language, so choosing it always gives the user something to install.
    """
    prim = normalize_code(primary)
    return [
        lang
        for code, lang in LANGUAGES.items()
        if code != prim
        and (get_translation_pair(prim, code) is not None or get_translation_pair(code, prim) is not None)
    ]


def default_translation_direction(
    doc_lang: str | None, secondary: str | None = None, installed_targets: Iterable[str] = ()
) -> tuple[str, str]:
    """Return the ``(source, target)`` pair used by the automatic translation mode.

    A document in a registered non-English language that has a pair into English is translated into
    English. Anything else (English, unknown or unpaired languages) is translated from English into
    the user's secondary language. Without a usable secondary language the first installed English
    model in ``installed_targets`` is used and, when none is installed, the first registered English
    target (only a label then: nothing can be translated until a model is installed).
    """
    code = normalize_code(doc_lang)
    if code and code != "en" and get_translation_pair(code, "en") is not None:
        return (code, "en")
    target = normalize_code(secondary)
    if not target or target == "en" or get_translation_pair("en", target) is None:
        target = _fallback_english_target(installed_targets)
    return ("en", target)


def _fallback_english_target(installed_targets: Iterable[str]) -> str:
    """First installed English -> language target, else the first registered English target."""
    for raw in installed_targets:
        code = normalize_code(raw)
        if code and code != "en" and get_translation_pair("en", code) is not None:
            return code
    return next(pair.to_code for pair in TRANSLATION_PAIRS if pair.from_code == "en")


def uses_generic_sanitizer(code: str | None) -> bool:
    """True when speech sanitization must use the language-neutral path for ``code``.

    Only a well-formed two-letter code that is either unregistered or registered without a
    dedicated sanitizer qualifies. ``None``, empty strings and any other value (for example
    'all' or 'english') keep the legacy behaviour of the language-specific sanitizer, so existing
    callers are unaffected.
    """
    norm = normalize_code(code)
    if len(norm) != 2 or not norm.isalpha():
        return False
    language = LANGUAGES.get(norm)
    return language is None or not language.has_sanitizer


def speech_language(*candidates: str | None) -> str:
    """Language whose reading rules apply: the first known candidate (voice, filter, document), else English.

    'all' (the voice filter's "every language" entry) and empty values are skipped. English is the fallback
    because it is the app's primary language; a voice in an unregistered language still keeps its own code,
    so it is read with the language-neutral sanitizer.
    """
    for code in candidates:
        if code and code.strip() and code.strip().lower() != "all":
            return code.strip()
    return "en"
