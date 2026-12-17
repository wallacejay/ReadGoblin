"""A finished translation is discarded when the target language changes, so the next click retranslates."""

import pytest
from PySide6.QtWidgets import QMessageBox

from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
from readgoblin.ui import workers
from readgoblin.ui.main_window import MainWindow

CONTROLLER = "readgoblin.ui.controllers.translation_controller"


@pytest.fixture
def setup(qapp, monkeypatch):
    monkeypatch.setattr("readgoblin.translation.argos_translator.ArgosTranslator.is_available", lambda self: True)
    for name in ("critical", "warning", "information"):
        monkeypatch.setattr(f"PySide6.QtWidgets.QMessageBox.{name}", lambda *a, **k: QMessageBox.StandardButton.Ok)
    started: list[tuple[str, str]] = []
    monkeypatch.setattr(
        workers.TranslateWorker, "start", lambda self: started.append((self.source_lang, self.target_lang))
    )
    secondary = {"code": "it"}
    monkeypatch.setattr(f"{CONTROLLER}.get_secondary_language", lambda: secondary["code"])

    win = MainWindow()
    win.show()
    doc = Document(path="sample.txt", name="sample.txt", format=DocumentFormat.TXT, size_bytes=40)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="Hello world. Welcome.",
        cleaned_text="Hello world. Welcome.",
        paragraphs=["Hello world. Welcome."],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language="en",
        selected_language="en",
    )
    win._is_file_document = True
    yield win, started, secondary
    win.translation_ctl.worker = None
    win.close()


def _translate(win, text):
    win.translation_ctl.on_action_translate_clicked()
    win.translation_ctl.on_translated(text)


def test_changing_target_language_retranslates_on_next_click(setup):
    win, started, secondary = setup
    _translate(win, "Ciao mondo. Benvenuti.")
    assert started == [("en", "it")]
    assert win.coord.extracted.translated_text == "Ciao mondo. Benvenuti."

    secondary["code"] = "fr"
    win.translation_ctl.on_action_translate_clicked()

    assert started == [("en", "it"), ("en", "fr")]
    assert win.coord.extracted.translated_text is None


def test_same_target_language_only_switches_tabs(setup):
    win, started, _ = setup
    _translate(win, "Ciao mondo. Benvenuti.")
    win.translation_ctl.on_action_translate_clicked()

    assert started == [("en", "it")]
    assert win.coord.extracted.translated_text == "Ciao mondo. Benvenuti."


def test_target_change_in_model_manager_returns_to_original(setup):
    win, started, secondary = setup
    _translate(win, "Ciao mondo. Benvenuti.")
    assert win.chk_translate.isChecked()

    secondary["code"] = "fr"
    win.translation_ctl.on_translation_models_updated()

    assert win.coord.extracted.translated_text is None
    assert win.coord.translate_enabled is False
    assert not win.chk_translate.isChecked()
    assert win.preview.currentWidget() is not win.preview.translated_edit
    assert started == [("en", "it")]
