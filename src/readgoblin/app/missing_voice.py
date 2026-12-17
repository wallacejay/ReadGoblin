"""Decide when to warn that a document's language has no voice to read it.

Purpose:
    Opening a document in a language without any available voice used to fail silently
    ("no voice available" appeared only after pressing Play). This module holds the pure
    decision (and the user's "don't show again" switch) so it can be tested without Qt widgets.

The alert is informational: it never blocks the application and never interrupts playback
(the UI layer in ``ui/missing_voice_alert.py`` enforces that).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from readgoblin.speech.base import Voice
from readgoblin.text.languages import get_language, normalize_code

logger = logging.getLogger(__name__)

SUPPRESS_KEY = "preferences/suppress_missing_voice_alert"


def is_alert_suppressed() -> bool:
    """True when the user chose "Don't show again" (default: alerts are on)."""
    try:
        from readgoblin.app.settings import app_settings

        val = app_settings().value(SUPPRESS_KEY, False)
    except Exception:
        return False
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def set_alert_suppressed(suppressed: bool) -> None:
    """Persist the "Don't show again" switch."""
    try:
        from readgoblin.app.settings import app_settings

        app_settings().setValue(SUPPRESS_KEY, bool(suppressed))
    except Exception:
        logger.debug("Could not persist the missing-voice alert switch", exc_info=True)


def _alert_language(language: str | None) -> str:
    """Return the two-letter code of ``language`` or '' when it is not a real language code.

    Values such as None, 'all' or 'auto' never trigger the alert.
    """
    code = normalize_code(language)
    return code if len(code) == 2 and code.isalpha() else ""


def language_has_voice(language: str | None, voices: Iterable[Voice]) -> bool:
    """True when at least one available voice speaks ``language``."""
    code = _alert_language(language)
    if not code:
        return False
    return any(v.available and normalize_code(v.language) == code for v in voices)


def should_alert(language: str | None, voices: Iterable[Voice]) -> bool:
    """True when the user should be told that ``language`` has no available voice."""
    code = _alert_language(language)
    if not code or is_alert_suppressed():
        return False
    return not language_has_voice(code, voices)


def language_display_name(language: str | None) -> str:
    """Human-readable name of a language code ('French', or 'FR' when unregistered)."""
    code = _alert_language(language)
    registered = get_language(code)
    return registered.name if registered is not None else code.upper()
