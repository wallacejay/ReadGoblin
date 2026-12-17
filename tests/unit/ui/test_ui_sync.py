from PySide6.QtWidgets import QApplication
import pytest

from readgoblin.ui.preview import DocumentPreviewWidget
from readgoblin.ui.main_window import MainWindow



def test_preview_widget_tabs(qapp):
    w = DocumentPreviewWidget()
    assert w.count() == 1
    assert w.tabText(0) == "Original"
    assert w.indexOf(w.translated_edit) == -1

    w.set_original_text("English text")
    assert w.original_edit.toPlainText() == "English text"
    assert w.currentIndex() == 0

    w.set_translated_text("Texto en español")
    assert w.translated_edit.toPlainText() == "Texto en español"
    assert w.indexOf(w.translated_edit) == 1
    assert "Translated" in w.tabText(1)
    assert w.isTabEnabled(1)
    assert w.currentIndex() == 1

    w.clear_translated()
    assert w.indexOf(w.translated_edit) == -1
    assert w.count() == 1
    assert w.currentIndex() == 0


def test_main_window_language_voice_sync(qapp):
    win = MainWindow()
    # Check that changing lang_combo updates voice_combo to only show voices of that language
    win.lang_combo.setCurrentText("es")
    for i in range(win.voice_combo.count()):
        v = win.voice_combo.itemData(i)
        if v is not None:
            assert v.language == "es"

    win.lang_combo.setCurrentText("en")
    for i in range(win.voice_combo.count()):
        v = win.voice_combo.itemData(i)
        if v is not None:
            assert v.language == "en"


def test_main_window_translation_sync(qapp, tmp_path):
    win = MainWindow()
    p = tmp_path / "english.txt"
    p.write_text("This is an English test file without accents.\n\nIt should be detected as English.", encoding="utf-8")
    win.open_path(str(p))
    assert win.preview.original_edit.toPlainText() != ""
    assert win.lang_combo.currentText() == "en"

    # Simulate translation completion
    win.coord.set_translate(True)
    win._on_translated("Texto traducido de prueba")

    assert win.preview.translated_edit.toPlainText() == "Texto traducido de prueba"
    assert win.preview.currentIndex() == 1
    assert win.lang_combo.currentText() == "es"
    v = win.voice_combo.currentData()
    if v is not None:
        assert v.language == "es"
