"""Choosing the translation language when translating, and never translating a translation."""

import pytest
from PySide6.QtWidgets import QDialog, QMessageBox

from readgoblin.app import language_prefs
from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
from readgoblin.translation import argos_translator
from readgoblin.ui import workers
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.translate_dialog import MANAGE_MODELS, TranslateTargetDialog

ORIGINAL = "Hello world. Welcome."


@pytest.fixture
def setup(qapp, monkeypatch):
    monkeypatch.setattr("readgoblin.translation.argos_translator.ArgosTranslator.is_available", lambda self: True)
    for name in ("critical", "warning", "information"):
        monkeypatch.setattr(f"PySide6.QtWidgets.QMessageBox.{name}", lambda *a, **k: QMessageBox.StandardButton.Ok)
    started: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        workers.TranslateWorker, "start", lambda self: started.append((self.text, self.source_lang, self.target_lang))
    )
    installed = {"targets": ["es", "fr"]}
    monkeypatch.setattr(argos_translator, "installed_english_targets", lambda: list(installed["targets"]))
    language_prefs.set_secondary_language("es")
    asked: list[list[tuple[str, str]]] = []
    answer = {"result": int(QDialog.DialogCode.Accepted), "pick": None}

    def fake_exec(dialog):
        asked.append(list(dialog.directions))
        if answer["pick"] is not None:
            dialog.cards[dialog.directions.index(answer["pick"])].radio.setChecked(True)
        return answer["result"]

    monkeypatch.setattr(TranslateTargetDialog, "exec", fake_exec)

    win = MainWindow()
    win.show()
    yield win, started, asked, answer, installed
    win.translation_ctl.worker = None
    win.close()


def _load(win, language="en"):
    doc = Document(path="sample.txt", name="sample.txt", format=DocumentFormat.TXT, size_bytes=40)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text=ORIGINAL,
        cleaned_text=ORIGINAL,
        paragraphs=[ORIGINAL],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language=language,
        selected_language=language,
    )
    win._is_file_document = True


def test_several_english_targets_ask_and_remember_the_choice(setup):
    win, started, asked, answer, _ = setup
    _load(win)
    answer["pick"] = ("en", "fr")
    win.translation_ctl.on_action_translate_clicked()
    assert asked == [[("en", "es"), ("en", "fr")]]  # only directions that start from the document's language
    assert started == [(ORIGINAL, "en", "fr")]
    assert language_prefs.get_secondary_language() == "fr"


def test_a_single_english_target_translates_without_asking(setup):
    win, started, asked, _, installed = setup
    installed["targets"] = ["es"]
    _load(win)
    win.translation_ctl.on_action_translate_clicked()
    assert asked == []
    assert started == [(ORIGINAL, "en", "es")]


def test_a_document_in_another_language_only_goes_to_english(setup):
    win, started, asked, _, _ = setup
    _load(win, "es")
    win.translation_ctl.on_action_translate_clicked()
    assert asked == []
    assert started == [(ORIGINAL, "es", "en")]


def test_cancelling_the_choice_does_not_translate(setup):
    win, started, asked, answer, _ = setup
    _load(win)
    answer["result"] = int(QDialog.DialogCode.Rejected)
    win.translation_ctl.on_action_translate_clicked()
    assert len(asked) == 1 and started == []


def test_manage_models_opens_the_manager_instead(setup, monkeypatch):
    win, started, _, answer, _ = setup
    _load(win)
    opened = []
    monkeypatch.setattr(win.translation_ctl, "open_translation_manager", lambda: opened.append(True))
    answer["result"] = MANAGE_MODELS
    win.translation_ctl.on_action_translate_clicked()
    assert opened == [True] and started == []


def test_translated_document_with_one_language_toggles_tabs_without_asking(setup):
    win, started, asked, _, installed = setup
    installed["targets"] = ["es"]
    _load(win)
    win.translation_ctl.on_action_translate_clicked()
    win.translation_ctl.on_translated("Hola mundo. Bienvenidos.")
    win.translation_ctl.on_action_translate_clicked()
    assert asked == [] and len(started) == 1
    assert win.preview.currentWidget() is win.preview.original_edit


def test_translated_document_offers_the_original_text(setup):
    from readgoblin.ui.translate_dialog import ORIGINAL

    win, started, asked, answer, _ = setup
    _load(win)
    answer["pick"] = ("en", "es")
    win.translation_ctl.on_action_translate_clicked()
    win.translation_ctl.on_translated("Hola mundo. Bienvenidos.")

    answer["pick"] = ORIGINAL
    win.translation_ctl.on_action_translate_clicked()
    assert asked[-1] == [ORIGINAL, ("en", "es"), ("en", "fr")]
    assert win.preview.currentWidget() is win.preview.original_edit
    assert win.coord.extracted.translated_text == "Hola mundo. Bienvenidos."  # kept for later
    assert len(started) == 1


def test_another_language_is_translated_from_the_original_text(setup):
    """Spanish, then French: the translator always receives the original English, never the Spanish."""
    win, started, asked, answer, _ = setup
    _load(win)
    answer["pick"] = ("en", "es")
    win.translation_ctl.on_action_translate_clicked()
    win.translation_ctl.on_translated("Hola mundo. Bienvenidos.")

    answer["pick"] = ("en", "fr")
    win.translation_ctl.on_action_translate_clicked()
    assert len(asked) == 2
    assert started == [(ORIGINAL, "en", "es"), (ORIGINAL, "en", "fr")]
    assert win.coord.extracted.translated_text is None  # the Spanish translation was discarded


def test_the_same_language_shows_the_existing_translation(setup):
    win, started, _, answer, _ = setup
    _load(win)
    answer["pick"] = ("en", "es")
    win.translation_ctl.on_action_translate_clicked()
    win.translation_ctl.on_translated("Hola mundo. Bienvenidos.")
    win.preview.show_original()
    win.translation_ctl.on_action_translate_clicked()
    assert len(started) == 1
    assert win.coord.extracted.translated_text == "Hola mundo. Bienvenidos."
    assert win.preview.currentWidget() is win.preview.translated_edit


def test_the_menu_has_a_single_translate_entry(setup):
    win = setup[0]
    texts = [a.text() for a in win.main_menu.actions()]
    assert sum("Translate" in t and "Model" not in t for t in texts) == 1
