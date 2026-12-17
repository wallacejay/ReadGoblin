"""User preference: the optional secondary language that goes with English.

Purpose:
    ReadGoblin always supports English. The user may add one secondary language, which decides
    which voice and translation pairs the first-run setup offers and the default translation
    direction for English documents. The choice lives in ``preferences/secondary_language``.

Default:
    Until the user chooses, the secondary language follows the operating system's UI language
    when that is a registered language other than English; otherwise there is none. No language
    is preferred over another. An explicit choice of no secondary language is stored as ``"none"``.
"""

from __future__ import annotations

import logging

from readgoblin.text.languages import is_supported, normalize_code, secondary_language_choices

logger = logging.getLogger(__name__)

SECONDARY_LANGUAGE_KEY = "preferences/secondary_language"
NO_SECONDARY = "none"


def _system_ui_languages() -> list[str]:
    """BCP 47 tags of the operating system's UI languages, most preferred first."""
    try:
        from PySide6.QtCore import QLocale

        return [str(tag) for tag in QLocale.system().uiLanguages()]
    except Exception:
        logger.debug("Could not read the system UI languages", exc_info=True)
        return []


def system_secondary_language() -> str | None:
    """Secondary language suggested by the operating system, or None.

    The first registered language among the system UI languages decides: English (the primary
    language) means no secondary language, and so does a list without any registered language.
    """
    choices = {lang.code for lang in secondary_language_choices("en")}
    for tag in _system_ui_languages():
        code = normalize_code(tag)
        if code == "en":
            return None
        if code in choices:
            return code
    return None


def get_secondary_language() -> str | None:
    """Return the chosen secondary language code, or None when the user chose none.

    An unset or unreadable value follows the system language (see module docstring); a stored
    code that is no longer registered counts as no secondary language.
    """
    try:
        from readgoblin.app.settings import app_settings

        raw = app_settings().value(SECONDARY_LANGUAGE_KEY, None)
    except Exception:
        raw = None
    if raw is None or str(raw).strip() == "":
        return system_secondary_language()
    value = str(raw).strip().lower()
    if value == NO_SECONDARY:
        return None
    code = normalize_code(value)
    return code if is_supported(code) and code != "en" else None


def set_secondary_language(code: str | None) -> None:
    """Persist the secondary language (``None`` stores an explicit "no secondary language")."""
    try:
        from readgoblin.app.settings import app_settings

        norm = normalize_code(code)
        value = norm if norm and norm != "en" and is_supported(norm) else NO_SECONDARY
        app_settings().setValue(SECONDARY_LANGUAGE_KEY, value)
    except Exception:
        logger.debug("Could not persist the secondary language", exc_info=True)
