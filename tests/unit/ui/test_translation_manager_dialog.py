"""
Unit tests for TranslationManagerDialog and related menu integration.
"""

from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import Qt

from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.translation_manager_dialog import (
    SUPPORTED_TRANSLATION_PAIRS,
    TranslationManagerDialog,
    get_argos_packages_dir,
)


def test_translation_manager_dialog_structure(qapp):
    dlg = TranslationManagerDialog()
    assert dlg.windowTitle() == "Translation Model Manager — ReadGoblin"
    assert dlg.table.columnCount() == 5
    assert dlg.table.rowCount() == len(SUPPORTED_TRANSLATION_PAIRS)

    # Verify English -> Spanish row
    direction_item = dlg.table.item(0, 0)
    assert direction_item is not None
    assert "English" in direction_item.text()
    assert "Spanish" in direction_item.text()

    pkg_item = dlg.table.item(0, 1)
    assert pkg_item.text() == "translate-en_es"

    # Verify buttons exist
    assert hasattr(dlg, "btn_open_folder")
    assert not hasattr(dlg, "btn_install_file")
    assert hasattr(dlg, "btn_close")
    assert hasattr(dlg, "progress_container")
    assert not dlg.progress_container.isVisible()
    dlg.close()


def test_translation_manager_dialog_models_map(qapp, monkeypatch):
    mock_pkg = MagicMock()
    mock_pkg.from_code = "en"
    mock_pkg.to_code = "es"
    mock_pkg.package_version = "1.0"

    monkeypatch.setattr(
        "argostranslate.package.get_installed_packages",
        lambda: [mock_pkg],
    )

    dlg = TranslationManagerDialog()
    installed_map = dlg._get_installed_packages_map()
    assert ("en", "es") in installed_map

    # Action widget in column 4 should contain [✓ Installed] and [✕]
    from PySide6.QtWidgets import QLabel, QPushButton
    action_widget = dlg.table.cellWidget(0, 4)
    assert action_widget is not None
    lbl = action_widget.findChild(QLabel)
    assert lbl is not None
    assert "Installed" in lbl.text()

    btn_del = action_widget.findChild(QPushButton)
    assert btn_del is not None
    assert btn_del.text() == "✕"
    dlg.close()


def test_translation_manager_dialog_open_folder(qapp, monkeypatch):
    dlg = TranslationManagerDialog()
    opened_urls = []
    monkeypatch.setattr(
        "PySide6.QtGui.QDesktopServices.openUrl",
        lambda url: opened_urls.append(url.toString()),
    )
    dlg._open_models_folder()
    assert len(opened_urls) == 1
    assert "argos-translate" in opened_urls[0] or "packages" in opened_urls[0]
    dlg.close()


def test_main_window_menu_actions_and_dialog_open(qapp, monkeypatch):
    win = MainWindow()
    assert hasattr(win, "action_manage_trans_models")

    # Verify Open Voices Folder is NOT present in the popup menu actions
    popup_texts = [a.text() for a in win.main_menu.actions()]
    assert not any("Open Voices Folder" in t for t in popup_texts)

    # Verify Manage/Download Translation Models IS present
    assert any("Translation Models" in t for t in popup_texts)
    assert any("Manage Voices" in t for t in popup_texts)
    assert any("Export Audio" in t for t in popup_texts)
    assert any("Translate Document" in t for t in popup_texts)

    # Triggering action opens the dialog
    opened = []
    monkeypatch.setattr(
        TranslationManagerDialog,
        "exec",
        lambda self: opened.append(True),
    )
    win.action_manage_trans_models.trigger()
    assert len(opened) == 1
    win.close()


@pytest.fixture
def prefs(qapp):
    """Isolate the two preferences the dialog writes and restore them afterwards."""
    from PySide6.QtCore import QSettings

    settings = QSettings("ReadGoblin", "ReadGoblin")
    keys = ("preferences/secondary_language",)
    saved = {k: settings.value(k, None) for k in keys}
    settings.setValue("preferences/secondary_language", "es")
    yield settings
    for key, value in saved.items():
        if value is None:
            settings.remove(key)
        else:
            settings.setValue(key, value)


def _dialog_with_installed(monkeypatch, *pairs):
    pkg = MagicMock()
    pkg.package_version = "1.0"
    monkeypatch.setattr(
        TranslationManagerDialog, "_get_installed_packages_map", lambda self: {pair: pkg for pair in pairs}
    )
    return TranslationManagerDialog()


def test_target_language_is_chosen_when_translating_not_in_the_manager(prefs, monkeypatch):
    dlg = _dialog_with_installed(monkeypatch, ("en", "es"), ("en", "fr"))
    assert not hasattr(dlg, "target_combo")
    assert "when you press Translate" in dlg.lbl_mode_info.text()
    dlg.close()


def test_installing_label_fits_inside_the_action_button(prefs, monkeypatch):
    dlg = _dialog_with_installed(monkeypatch)  # nothing installed: every row has a Download button
    key = ("en", "es")
    button = dlg._download_buttons[key]
    assert button.maximumWidth() == 84  # the normal, compact width

    dlg._lock_cancel_button(key)

    assert button.text() == "Installing…"
    assert not button.isEnabled()
    needed = button.fontMetrics().horizontalAdvance(button.text()) + 2 * 8  # text + the compact padding
    assert button.maximumWidth() >= needed
    assert button.maximumWidth() <= dlg.table.columnWidth(4) - 8  # and it still fits the Action cell
    assert button.property("installing") == "true"  # selects the QSS rule that leaves room for the descender
    dlg.close()


def test_main_window_translation_disabled_when_no_models(qapp, monkeypatch):
    monkeypatch.setattr(
        "readgoblin.translation.argos_translator.has_installed_translation_models",
        lambda: False,
    )
    monkeypatch.setattr(
        "readgoblin.translation.argos_translator.ArgosTranslator.is_available",
        lambda self: False,
    )

    win = MainWindow()
    # When no models are installed:
    assert not win.btn_action_translate.isEnabled()
    assert not win.action_translate_menu.isEnabled()
    assert "Download Translation Models" in win.action_manage_trans_models.text()
    assert "📥" in win.action_manage_trans_models.text()
    assert "No translation model installed" in win.btn_action_translate.toolTip()

    # If document has translated text, button should be enabled to toggle view
    from pathlib import Path
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    doc = ExtractedDocument(
        document=Document(name="doc.txt", path=Path("doc.txt"), format=DocumentFormat.TXT, size_bytes=100),
        original_text="Hello",
        cleaned_text="Hello",
        translated_text="Hola",
        paragraphs=["Hello"],
        selected_language="en",
        detected_language="en",
    )
    win.coord.extracted = doc
    win._reset_action_buttons()
    assert win.btn_action_translate.isEnabled()
    assert win.action_translate_menu.isEnabled()

    win.close()


def test_main_window_translation_direction_routing(qapp):
    from pathlib import Path
    from PySide6.QtCore import QSettings
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument

    win = MainWindow()
    settings = QSettings("ReadGoblin", "ReadGoblin")

    # 1. English document goes into the secondary language
    doc_en = ExtractedDocument(
        document=Document(name="doc_en.txt", path=Path("doc_en.txt"), format=DocumentFormat.TXT, size_bytes=100),
        original_text="This is English text.",
        cleaned_text="This is English text.",
        paragraphs=["This is English text."],
        selected_language="en",
        detected_language="en",
    )
    win.coord.extracted = doc_en
    assert win._get_translation_direction() == ("en", "es")

    # 2. Spanish document goes to English
    doc_es = ExtractedDocument(
        document=Document(name="doc_es.txt", path=Path("doc_es.txt"), format=DocumentFormat.TXT, size_bytes=100),
        original_text="Este es un texto en español.",
        cleaned_text="Este es un texto en español.",
        paragraphs=["Este es un texto en español."],
        selected_language="es",
        detected_language="es",
    )
    win.coord.extracted = doc_es
    assert win._get_translation_direction() == ("es", "en")

    # 3. A manual mode saved by an older version is ignored: the direction is always automatic
    settings.setValue("preferences/translation_mode", "en_es")
    assert win._get_translation_direction() == ("es", "en")
    settings.remove("preferences/translation_mode")
    win.close()


def test_preview_set_translated_text_target_language_tabs(qapp):
    from readgoblin.ui.preview import DocumentPreviewWidget

    preview = DocumentPreviewWidget()
    preview.set_translated_text("Hola mundo", target_lang="es")
    idx = preview.indexOf(preview.translated_edit)
    assert idx != -1
    assert preview.tabText(idx) == "Translated (ES)"

    preview.set_translated_text("Hello world", target_lang="en")
    assert preview.tabText(idx) == "Translated (EN)"

    preview.clear_translated()
    assert preview.indexOf(preview.translated_edit) == -1
    preview.close()


def test_reset_translation_cache_clears_installed_translates():
    from unittest.mock import MagicMock
    from readgoblin.translation.argos_translator import reset_translation_cache
    import argostranslate.translate as trans

    dummy_entry = MagicMock()
    dummy_entry.cached_translation.underlying.translator = MagicMock()
    trans.installed_translates.append(dummy_entry)

    assert len(trans.installed_translates) > 0
    reset_translation_cache()
    assert len(trans.installed_translates) == 0
    assert dummy_entry.cached_translation.underlying.translator is None


def test_installed_badge_color_adapts_to_theme(qapp, monkeypatch):
    """The Installed badge is styled through the Forge stylesheet role, in both themes."""
    from PySide6.QtWidgets import QLabel

    from readgoblin.ui.theme import get_theme_stylesheet
    from readgoblin.ui.theme_tokens import get_tokens

    mock_pkg = MagicMock()
    mock_pkg.from_code = "en"
    mock_pkg.to_code = "es"
    mock_pkg.package_version = "1.0"
    monkeypatch.setattr("argostranslate.package.get_installed_packages", lambda: [mock_pkg])

    dlg = TranslationManagerDialog()
    dlg._refresh_models_table()
    lbl = dlg.table.cellWidget(0, 4).findChild(QLabel)
    assert lbl.property("role") == "ok"
    assert lbl.styleSheet() == ""  # no inline styling
    for dark in (True, False):
        ok = get_tokens(dark)["okText"]
        assert f'QLabel[role="ok"] {{ font-size: 11px; font-weight: bold; color: {ok}; }}' in get_theme_stylesheet(dark)
    dlg.close()


def test_translation_manager_dialog_close_keeps_the_download_running(qapp):
    """Closing TranslationManagerDialog while a model downloads leaves the download to the manager."""
    from readgoblin.ui.translation_download import get_translation_download_manager

    dlg = TranslationManagerDialog()
    manager = get_translation_download_manager()
    mock_worker = MagicMock()
    manager._worker = mock_worker
    manager._key = ("en", "es")

    asked = []
    with patch("PySide6.QtWidgets.QMessageBox.question", side_effect=lambda *a, **k: asked.append(a)):
        dlg.close()

    assert asked == []  # no "cancel the download?" question
    mock_worker.cancel.assert_not_called()
    assert manager.is_active()
    manager._worker = None
    manager._key = None




