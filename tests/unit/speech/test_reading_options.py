"""Reading rules selectable by the user: each option changes narration exactly as documented."""
import pytest

from readgoblin.speech.reading_options import (
    PROFILES,
    ReadingOptions,
    get_reading_options,
    matching_profile,
    set_reading_options,
)
from readgoblin.speech.sanitize import sanitize_for_tts


@pytest.fixture(autouse=True)
def _restore_options():
    previous = get_reading_options()
    yield
    set_reading_options(previous)


def test_standard_profile_is_the_intermediate_profile():
    standard = PROFILES["standard"]
    assert matching_profile(standard) == "standard"
    assert standard.skip_emails and standard.skip_affiliations and standard.skip_captions
    assert not (standard.skip_references or standard.skip_tables or standard.condense_formulas)
    assert ReadingOptions() != standard
    assert matching_profile(ReadingOptions(spell_dates=False, skip_emails=True)) is None


def test_links_option():
    text = "See https://example.com/paper now."
    assert "example" not in sanitize_for_tts(text, lang="en", options=ReadingOptions(skip_links=True))
    assert "example dot com" in sanitize_for_tts(text, lang="en", options=ReadingOptions(skip_links=False))


def test_emails_option():
    text = "Contact jane@lab.edu today."
    assert "at lab dot edu" in sanitize_for_tts(text, lang="en", options=ReadingOptions(skip_emails=False))
    out = sanitize_for_tts(text, lang="en", options=ReadingOptions(skip_emails=True))
    assert "lab" not in out and "jane" not in out


def test_footnote_marks_option():
    text = "The effect was regulated1,2 in cells."
    assert sanitize_for_tts(text, lang="en", options=ReadingOptions(strip_footnote_marks=True)) == (
        "The effect was regulated in cells."
    )
    assert "regulated1" in sanitize_for_tts(text, lang="en", options=ReadingOptions(strip_footnote_marks=False))


def test_dates_option():
    text = "Accepted 2020-12-05."
    assert "December 5, 2020" in sanitize_for_tts(text, lang="en", options=ReadingOptions(spell_dates=True))
    assert "December" not in sanitize_for_tts(text, lang="en", options=ReadingOptions(spell_dates=False))


def test_active_options_apply_when_none_passed_and_cache_is_keyed_on_them():
    text = "Mail jane@lab.edu."
    set_reading_options(ReadingOptions(skip_emails=False))
    spoken = sanitize_for_tts(text, lang="en")
    set_reading_options(ReadingOptions(skip_emails=True))
    assert sanitize_for_tts(text, lang="en") != spoken


def test_explicit_speak_links_overrides_only_the_link_rule():
    set_reading_options(ReadingOptions(skip_emails=True))
    out = sanitize_for_tts("Visit example.com or jane@lab.edu", lang="en", speak_links=True)
    assert "example dot com" in out and "jane" not in out


def test_condense_formulas_replaces_long_symbol_runs_only():
    on = ReadingOptions(condense_formulas=True)
    text = "The force is F = q(-q) 4 pi Omega o -2dz |, 2d| 3 = q z 16 + 2 x1 over the plane."
    out = sanitize_for_tts("We find ( f ) = 4 x 3 + 2 x 2 + x = 1 + 4 y 5 afterwards. Next, E = mc2 holds.", lang="en", options=on)
    assert "equation" in out and "afterwards." in out
    assert "equation" not in sanitize_for_tts("The energy E = mc2 holds in vacuum.", lang="en", options=on)
    assert "equation" not in sanitize_for_tts(text, lang="en", options=ReadingOptions(condense_formulas=False))
    es = sanitize_for_tts("Obtenemos ( f ) = 4 x 3 + 2 x 2 + x = 1 + 4 y 5 al final.", lang="es", options=on)
    assert "ecuación" in es and "al final" in es


def test_condense_formulas_keeps_prose_abbreviations_and_ending_punctuation():
    on = ReadingOptions(condense_formulas=True)
    out = sanitize_for_tts("As shown in Fig. 6-2. The result is a = 4 x 3 + 2 x 2 + x = 1 + 4 y 5.", lang="en", options=on)
    assert "figure" in out and out.rstrip().endswith("equation.")


def test_content_only_profile_enables_every_rule():
    import dataclasses

    assert all(getattr(PROFILES["content_only"], f.name) for f in dataclasses.fields(ReadingOptions))


def test_factory_setting_is_content_only(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from readgoblin.speech import reading_options

    empty = QSettings(str(tmp_path / "empty.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr("readgoblin.app.settings.app_settings", lambda: empty)
    assert reading_options.load_reading_options() == PROFILES["content_only"]
