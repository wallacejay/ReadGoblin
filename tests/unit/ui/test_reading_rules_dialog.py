"""Reading rules dialog: profiles drive the checkboxes and OK applies them."""
import pytest

pytest.importorskip("PySide6")

from readgoblin.speech.reading_options import PROFILES, ReadingOptions, get_reading_options, set_reading_options
from readgoblin.ui.reading_rules_dialog import ReadingRulesDialog


@pytest.fixture(autouse=True)
def _restore():
    previous = get_reading_options()
    yield
    set_reading_options(previous)


def test_profile_choice_sets_checkboxes_and_manual_change_becomes_custom(qapp, monkeypatch):
    monkeypatch.setattr("readgoblin.ui.reading_rules_dialog.save_reading_options", lambda o: None)
    dlg = ReadingRulesDialog()
    assert dlg.options() == ReadingOptions()
    dlg.profile_combo.setCurrentIndex(dlg.profile_combo.findData("literal"))
    dlg._on_profile_chosen(dlg.profile_combo.currentIndex())
    assert dlg.options() == PROFILES["literal"]
    dlg.checks["spell_dates"].setChecked(True)
    assert dlg.profile_combo.currentData() is None
    dlg._accept()
    assert get_reading_options() == dlg.options()
