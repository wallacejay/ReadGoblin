"""User-selectable reading rules (what the narration skips or spells out).

Speech-stage options only: they are applied while narrating (inside ``sanitize_for_tts`` or by the
coordinator silencing whole paragraphs) and never change the document text, so toggling them takes
effect immediately without re-opening the file.
The options object is frozen/hashable because it is part of the sanitize cache key.
"""

from __future__ import annotations

import dataclasses
import threading
from dataclasses import dataclass

_SETTINGS_GROUP = "reading_rules"


@dataclass(frozen=True)
class ReadingOptions:
    """Speech-stage reading rules. Defaults are the neutral baseline (the app's own profiles are in PROFILES)."""

    skip_links: bool = True  # web links and DOIs are not spoken
    skip_emails: bool = False  # e-mail addresses are spoken unless skipped
    strip_footnote_marks: bool = True  # note numbers glued to words ('regulated1,2') are dropped
    spell_dates: bool = True  # ISO dates (2020-12-05) are read as dates
    condense_formulas: bool = False  # long runs of mathematical symbols are read as the single word 'equation'
    skip_affiliations: bool = False  # author affiliations / contact lines in the front matter stay silent
    skip_references: bool = False  # the bibliography stays silent
    skip_captions: bool = False  # figure and table captions stay silent
    skip_tables: bool = False  # table data and number-dominated blocks stay silent


PROFILES: dict[str, ReadingOptions] = {
    # Intermediate: drops what is almost never content and is detected reliably; references, data
    # tables and formula condensing (lossy or heuristic) stay on in the narration.
    "standard": ReadingOptions(skip_emails=True, skip_affiliations=True, skip_captions=True),
    "content_only": ReadingOptions(
        skip_emails=True,
        condense_formulas=True,
        skip_affiliations=True,
        skip_references=True,
        skip_captions=True,
        skip_tables=True,
    ),
    "literal": ReadingOptions(skip_links=False, skip_emails=False, strip_footnote_marks=False, spell_dates=False),
}

_lock = threading.Lock()
_active = ReadingOptions()


def get_reading_options() -> ReadingOptions:
    """Return the options currently applied to narration."""
    return _active


def set_reading_options(options: ReadingOptions) -> None:
    """Replace the active options (the sanitize cache is keyed on them, so no flush is needed)."""
    global _active
    with _lock:
        _active = options


def matching_profile(options: ReadingOptions) -> str | None:
    """Name of the profile equal to ``options``, or None for a custom combination."""
    for name, profile in PROFILES.items():
        if profile == options:
            return name
    return None


def load_reading_options() -> ReadingOptions:
    """Read the saved options from QSettings.

    Keys that were never saved fall back to the ``content_only`` profile (every rule on), which is the
    factory setting of the app. ``ReadingOptions()`` itself stays the neutral "standard" behaviour.
    """
    from readgoblin.app.settings import app_settings

    settings = app_settings()
    factory = PROFILES["content_only"]
    values = {}
    for field in dataclasses.fields(ReadingOptions):
        raw = settings.value(f"{_SETTINGS_GROUP}/{field.name}", getattr(factory, field.name))
        values[field.name] = raw if isinstance(raw, bool) else str(raw).lower() == "true"
    return ReadingOptions(**values)


def save_reading_options(options: ReadingOptions) -> None:
    """Persist the options to QSettings."""
    from readgoblin.app.settings import app_settings

    settings = app_settings()
    for field in dataclasses.fields(ReadingOptions):
        settings.setValue(f"{_SETTINGS_GROUP}/{field.name}", getattr(options, field.name))
