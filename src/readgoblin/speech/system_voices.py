"""
System voices provider: language mapping and user switches for OS speech voices.

Purpose:
    The operating system (Windows SAPI5) may expose voices in many languages. This module
    holds the pure logic that decides which language each system voice speaks and which of
    them the user has switched off. It has no Qt-widget and no COM dependency, so it can be
    tested without Windows.

Design:
    - The language of a voice comes from its SAPI ``Language`` attribute (a hexadecimal
      LCID such as ``409`` for en-US or ``40C`` for fr-FR), never from name heuristics.
    - The provider reuses the existing ``provider_enabled_<id>`` switch of the voice
      catalog (master switch) and adds one list of switched-off languages.
    - ``filter_system_voices`` is the single place that applies both switches.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable

from readgoblin.speech.base import Voice
from readgoblin.speech.voice_catalog import (
    SYSTEM_DISABLED_LANGUAGES_KEY,
    SYSTEM_PROVIDER_ID,
    is_provider_enabled,
    set_provider_enabled,
)

logger = logging.getLogger(__name__)

DISABLED_LANGUAGES_KEY = SYSTEM_DISABLED_LANGUAGES_KEY

# Windows primary language identifier (the low 10 bits of an LCID) -> ISO 639-1 code.
_PRIMARY_LANGUAGE_TO_ISO: dict[int, str] = {
    0x01: "ar",
    0x02: "bg",
    0x03: "ca",
    0x04: "zh",
    0x05: "cs",
    0x06: "da",
    0x07: "de",
    0x08: "el",
    0x09: "en",
    0x0A: "es",
    0x0B: "fi",
    0x0C: "fr",
    0x0D: "he",
    0x0E: "hu",
    0x0F: "is",
    0x10: "it",
    0x11: "ja",
    0x12: "ko",
    0x13: "nl",
    0x14: "no",
    0x15: "pl",
    0x16: "pt",
    0x18: "ro",
    0x19: "ru",
    0x1A: "hr",
    0x1B: "sk",
    0x1D: "sv",
    0x1E: "th",
    0x1F: "tr",
    0x21: "id",
    0x22: "uk",
    0x24: "sl",
    0x25: "et",
    0x26: "lv",
    0x27: "lt",
    0x2A: "vi",
    0x2D: "eu",
    0x39: "hi",
    0x3E: "ms",
    0x56: "gl",
}


def lcid_to_language(value: object) -> str | None:
    """
    Map a SAPI ``Language`` attribute to an ISO 639-1 code.

    Args:
        value: The attribute text (hexadecimal LCIDs separated by ``;``, e.g. ``"409"`` or
            ``"40C;9"``) or an integer LCID.

    Returns:
        The ISO code of the first identifier that maps to a known language, or None when the
        value is empty, malformed or unknown.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        parts: list[int] = [value]
    else:
        parts = []
        for chunk in str(value).replace(",", ";").split(";"):
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                parts.append(int(chunk, 16))
            except ValueError:
                continue
    for lcid in parts:
        if lcid <= 0:
            continue
        code = _PRIMARY_LANGUAGE_TO_ISO.get(lcid & 0x3FF)
        if code:
            return code
    return None


def get_disabled_languages() -> set[str]:
    """Return the ISO codes whose system voices the user has switched off."""
    try:
        from readgoblin.app.settings import app_settings

        raw = app_settings().value(DISABLED_LANGUAGES_KEY, "[]")
        if isinstance(raw, str):
            try:
                data = json.loads(raw)
            except Exception:
                data = []
        elif isinstance(raw, (list, tuple, set)):
            data = list(raw)
        else:
            data = []
        return {str(c).strip().lower() for c in data if str(c).strip()}
    except Exception:
        return set()


def _save_disabled_languages(codes: Iterable[str]) -> None:
    try:
        from readgoblin.app.settings import app_settings

        app_settings().setValue(DISABLED_LANGUAGES_KEY, json.dumps(sorted(set(codes))))
    except Exception:
        logger.debug("Could not persist the disabled system-voice languages", exc_info=True)


def is_language_enabled(language: str) -> bool:
    """True unless the user switched the given language off for system voices."""
    return (language or "").strip().lower() not in get_disabled_languages()


def set_language_enabled(language: str, enabled: bool) -> None:
    """Switch the system voices of one language on or off."""
    code = (language or "").strip().lower()
    if not code:
        return
    disabled = get_disabled_languages()
    if enabled:
        disabled.discard(code)
    else:
        disabled.add(code)
    _save_disabled_languages(disabled)


def is_system_provider_enabled() -> bool:
    """Master switch of the system voices provider (default on)."""
    return is_provider_enabled(SYSTEM_PROVIDER_ID)


def set_system_provider_enabled(enabled: bool) -> None:
    """Set the master switch of the system voices provider."""
    set_provider_enabled(SYSTEM_PROVIDER_ID, enabled)


def reset_system_voice_switches() -> None:
    """Switch the provider on and clear every per-language switch."""
    set_provider_enabled(SYSTEM_PROVIDER_ID, True)
    try:
        from readgoblin.app.settings import app_settings

        app_settings().remove(DISABLED_LANGUAGES_KEY)
    except Exception:
        logger.debug("Could not clear the disabled system-voice languages", exc_info=True)


def filter_system_voices(voices: Iterable[Voice]) -> list[Voice]:
    """
    Apply the user's switches to a list of system voices.

    Returns:
        An empty list when the provider is switched off, otherwise the voices whose language
        has not been switched off.
    """
    items = list(voices)
    if not is_system_provider_enabled():
        return []
    disabled = get_disabled_languages()
    if not disabled:
        return items
    return [v for v in items if (v.language or "").lower() not in disabled]


def languages_of(voices: Iterable[Voice]) -> list[str]:
    """Sorted distinct language codes of the available voices."""
    return sorted({(v.language or "").lower() for v in voices if v.available and v.language})


def languages_left_without_voice(
    system_voices: Iterable[Voice],
    other_voices: Iterable[Voice],
    switched_off: Iterable[str],
) -> list[str]:
    """
    Languages that would have no available voice if ``switched_off`` were disconnected.

    Args:
        system_voices: All installed system voices (before filtering).
        other_voices: Available voices of every other provider (Piper, Sherpa...).
        switched_off: Language codes about to be disconnected. Pass the codes of all system
            voices to evaluate the master switch.

    Returns:
        Sorted language codes that currently have at least one available voice, and would
        have none afterwards.
    """
    off = {(c or "").lower() for c in switched_off}
    system = [v for v in system_voices if v.available]
    others = {(v.language or "").lower() for v in other_voices if v.available}
    system_langs = {(v.language or "").lower() for v in system if v.language}
    now = others | system_langs
    after = others | (system_langs - off)
    return sorted(c for c in now if c and c not in after)


def pick_replacement_voice(active: Voice | None, candidates: Iterable[Voice]) -> Voice | None:
    """
    Choose the voice that should take over when ``active`` is no longer usable.

    Prefers an available voice of the same language, different from the active one.
    """
    if active is None:
        return None
    lang = (active.language or "").lower()
    for v in candidates:
        if v.available and v.id != active.id and (v.language or "").lower() == lang:
            return v
    return None
