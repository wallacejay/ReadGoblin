"""Settings dialog: tabs, applying General and Reading Rules, and the reorganized menus."""
import pytest

pytest.importorskip("PySide6")

from readgoblin.speech.reading_options import PROFILES, get_reading_options, set_reading_options
from readgoblin.ui.settings_dialog import SettingsDialog, folder_size, human_size


@pytest.fixture(autouse=True)
def _restore_reading_options():
    previous = get_reading_options()
    yield
    set_reading_options(previous)


@pytest.mark.parametrize(
    ("size", "text"),
    [(0, "0 B"), (512, "512 B"), (2048, "2 KB"), (61 * 1024 * 1024, "61.0 MB"), (3 * 1024**3, "3.0 GB")],
)
def test_human_size(size, text):
    assert human_size(size) == text


def test_folder_size_sums_files_and_tolerates_missing_folders(tmp_path):
    (tmp_path / "a").write_bytes(b"x" * 10)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b").write_bytes(b"y" * 5)
    assert folder_size(tmp_path) == 15
    assert folder_size(tmp_path / "missing") == 0
    assert folder_size(None) == 0


def test_settings_tabs(qapp):
    from PySide6.QtWidgets import QWidget

    dlg = SettingsDialog(QWidget())
    tabs = [dlg.tabs.tabText(i) for i in range(dlg.tabs.count())]
    assert tabs == ["General", "Reading Rules", "Storage", "Keyboard Shortcuts"]


def test_help_box_and_settings_tab_list_the_same_shortcuts():
    from readgoblin.ui.shortcuts import SHORTCUTS, shortcuts_table_html

    html = shortcuts_table_html()
    assert all(keys in html and action in html for keys, action in SHORTCUTS)
    assert ("Ctrl+,", "Settings") in SHORTCUTS


def test_accept_applies_reading_rules_alert_and_theme(qapp, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QWidget

    monkeypatch.setattr("readgoblin.ui.reading_rules_dialog.save_reading_options", lambda o: None)
    suppressed = {}
    monkeypatch.setattr("readgoblin.app.missing_voice.set_alert_suppressed", lambda v: suppressed.update(v=v))
    applied = []
    toggled = []

    class Win(QWidget):
        is_dark_theme = True
        playback_ctl = SimpleNamespace(apply_reading_rules=lambda: applied.append(True))

        def toggle_theme(self):
            toggled.append(True)

    dlg = SettingsDialog(Win())
    dlg.theme_combo.setCurrentIndex(dlg.theme_combo.findData(False))
    dlg.chk_missing_voice.setChecked(False)
    page = dlg.reading_page
    page.profile_combo.setCurrentIndex(page.profile_combo.findData("literal"))
    page._on_profile_chosen(page.profile_combo.currentIndex())
    dlg._accept()

    assert toggled == [True]
    assert suppressed == {"v": True}
    assert get_reading_options() == PROFILES["literal"]
    assert applied == [True]


def test_menus_offer_settings_and_no_longer_a_reading_menu(qapp):
    from readgoblin.ui.main_window import MainWindow

    w = MainWindow()
    titles = [a.text() for a in w.menuBar().actions()]
    assert "&Reading" not in titles
    assert w.action_settings.shortcut().toString() == "Ctrl+,"
    assert w.action_settings in w.main_menu.actions()
    w.close()


def test_reading_text_size_is_set_from_settings(qapp):
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.settings_dialog import SettingsDialog

    win = MainWindow()
    dlg = SettingsDialog(win)
    assert dlg.spin_font_size.value() == win.preview.get_font_size()
    assert (dlg.spin_font_size.minimum(), dlg.spin_font_size.maximum()) == (8, 28)
    target = 20 if win.preview.get_font_size() != 20 else 18
    dlg.spin_font_size.setValue(target)
    dlg._accept()
    assert win.preview.get_font_size() == target
    win.close()


def test_reading_profiles_have_short_names_and_a_visible_description(qapp):
    from PySide6.QtCore import Qt

    from readgoblin.ui.reading_rules_dialog import ReadingRulesPage

    page = ReadingRulesPage()
    combo = page.profile_combo
    names = [combo.itemText(i) for i in range(combo.count())]
    assert names == ["Standard", "Content only", "Literal", "Custom"]
    for i in range(combo.count()):
        assert combo.itemData(i, Qt.ItemDataRole.ToolTipRole)  # the description on hover
    combo.setCurrentIndex(names.index("Content only"))
    assert page.profile_description.text().startswith("Every rule on")
    combo.setCurrentIndex(names.index("Literal"))
    assert page.profile_description.text() == "Reads everything as written."
