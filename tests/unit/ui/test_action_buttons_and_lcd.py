"""
Unit tests for tab corner action buttons (Translate, Export), contextual cancel transitions,
mutual exclusion, and 5s/2s alternating LCD task status cycling.
"""

from unittest.mock import MagicMock
import pytest
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from readgoblin.app.state import AppState
from readgoblin.document.base import Document, ExtractedDocument, DocumentFormat
from readgoblin.speech.base import Voice
from readgoblin.ui.lcd_display import LCD_WIDTH
from readgoblin.ui.main_window import MainWindow



@pytest.fixture(autouse=True)
def _mock_argos_and_modals(monkeypatch):
    """Ensure offline translator is treated as available and modals do not hang headless CI."""
    monkeypatch.setattr(
        "readgoblin.translation.argos_translator.ArgosTranslator.is_available",
        lambda self: True,
    )
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.critical",
        lambda *args, **kwargs: QMessageBox.StandardButton.Ok,
    )
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.warning",
        lambda *args, **kwargs: QMessageBox.StandardButton.Ok,
    )
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.information",
        lambda *args, **kwargs: QMessageBox.StandardButton.Ok,
    )


def _create_mock_document(translated_text: str | None = None) -> ExtractedDocument:
    doc = Document(
        path="dummy.txt",
        name="dummy.txt",
        format=DocumentFormat.TXT,
        size_bytes=100,
    )
    return ExtractedDocument(
        document=doc,
        original_text="Hello world. Welcome to ReadGoblin.",
        cleaned_text="Hello world. Welcome to ReadGoblin.",
        paragraphs=["Hello world. Welcome to ReadGoblin."],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language="en",
        selected_language="en",
        translated_text=translated_text,
    )


def test_corner_buttons_initial_state(qapp, monkeypatch):
    from readgoblin.translation.argos_translator import ArgosTranslator

    # 1. Initial state when Argos translation model is available
    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: True)
    win_available = MainWindow()
    try:
        assert hasattr(win_available, "btn_action_translate")
        assert hasattr(win_available, "btn_action_export")
        assert win_available.btn_action_translate.text() == "🌐 Translate EN→ES"
        assert win_available.btn_action_export.text() == "💾 Export MP3"
        assert win_available.btn_action_translate.objectName() == "btn_corner_action"
        assert win_available.btn_action_export.objectName() == "btn_corner_action"
        assert win_available.btn_action_translate.isEnabled() is True
        assert win_available.btn_action_export.isEnabled() is True
        assert win_available.btn_export == win_available.btn_action_export
    finally:
        win_available.close()
        win_available.deleteLater()

    # 2. Initial state when Argos translation model is not available
    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: False)
    win_unavailable = MainWindow()
    try:
        assert win_unavailable.btn_action_translate.isEnabled() is False
        assert win_unavailable.btn_action_export.isEnabled() is True
    finally:
        win_unavailable.close()
        win_unavailable.deleteLater()


def test_translation_cancel_button_and_export_disabled(qapp, monkeypatch):
    win = MainWindow()
    win.coord.extracted = _create_mock_document()

    # Prevent background thread execution
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # Initiate translation
    win.on_translate_toggle(True)

    assert win.btn_action_translate.text() == "✕ Cancel Translate"
    assert win.btn_action_translate.objectName() == "btn_action_cancel"
    assert win.btn_action_translate.isEnabled()
    assert not win.btn_action_export.isEnabled()
    assert win.action_translate_menu.text() == "✕ Cancel Translate"
    assert not win.action_export_menu.isEnabled()
    assert win._active_task == "translate"

    # Progress update
    win._on_translate_progress(1, 2)
    assert win._task_status_text == "TRANSLATING 50%"

    # Cancel translation
    win.translation_ctl.cancel_translate()

    assert win.btn_action_translate.text() == "🌐 Translate EN→ES"
    assert win.btn_action_translate.objectName() == "btn_corner_action"
    assert win.btn_action_translate.isEnabled()
    assert win.btn_action_export.isEnabled()
    assert win.action_translate_menu.text() == "🌐 &Translate Document"
    assert win.action_export_menu.isEnabled()
    assert win._active_task == "none" or win._active_task is None


def test_export_cancel_button_and_translate_disabled(qapp, monkeypatch):
    win = MainWindow()
    win.coord.extracted = _create_mock_document()

    # Mock file dialog and voice
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: ("output.mp3", "MP3 Audio (*.mp3)"),
    )
    dummy_voice = Voice(id="dummy_v", name="Dummy Voice", language="en", engine="piper", available=True)
    win.voices = [dummy_voice]
    win.lang_combo.setCurrentText("en")
    monkeypatch.setattr(win, "_current_voice", lambda: dummy_voice)
    monkeypatch.setattr(win, "_engine_factory_for", lambda v: MagicMock())

    # Prevent thread from starting
    monkeypatch.setattr("readgoblin.ui.workers.ExportAudioWorker.start", lambda self: None)

    # Trigger export
    win.export_ctl.on_export_audio()

    assert win.btn_action_export.text() == "✕ Cancel Export"
    assert win.btn_action_export.objectName() == "btn_action_cancel"
    assert win.btn_action_export.isEnabled()
    assert not win.btn_action_translate.isEnabled()
    assert win._active_task == "export"

    # Cancel export
    win.export_ctl.cancel_export()

    assert win.btn_action_export.text() == "💾 Export MP3"
    assert win.btn_action_export.objectName() == "btn_corner_action"
    assert win.btn_action_export.isEnabled()
    assert win.btn_action_translate.isEnabled()
    assert win._active_task is None


def test_lcd_cycle_alternation(qapp):
    win = MainWindow()
    win._start_task_lcd("translate", "TRANSLATING 30%")

    # Continuous progress without automatic cycling to player state
    assert win.lbl_status.text() == "TRANSLATING 30%"
    assert win._lcd_show_task is True

    # User interacts with player (e.g. presses Play) -> flashes player action for 2s
    win._flash_player_action("PLAYING")
    assert win._lcd_show_task is False
    assert win.lbl_status.text() == "PLAYING"

    # When flash timer expires (tick) -> switches back to task progress
    win._on_lcd_cycle_tick()
    assert win._lcd_show_task is True
    assert win.lbl_status.text() == "TRANSLATING 30%"

    # Update task progress while in task view
    win._update_task_lcd("TRANSLATING 75%")
    assert win.lbl_status.text() == "TRANSLATING 75%"

    # Stop task LCD -> returns to player status text (e.g. IDLE when empty)
    win._stop_task_lcd()
    assert win._active_task is None
    assert win.lbl_status.text() == win._get_player_status_text()


def test_lcd_fixed_width(qapp):
    win = MainWindow()
    assert win.lcd_panel.maximumWidth() == win.lcd_panel.minimumWidth() == LCD_WIDTH
    win._start_task_lcd("export", "EXPORT 0% [        ]")
    assert win.lcd_panel.maximumWidth() == win.lcd_panel.minimumWidth() == LCD_WIDTH
    assert win.lcd_panel.clock.isHidden()  # task statuses use the whole row
    win._stop_task_lcd()
    assert not win.lcd_panel.clock.isHidden()
    assert win.lcd_panel.width() == LCD_WIDTH


def test_on_open_halts_worker_and_tasks(qapp, monkeypatch):
    win = MainWindow()
    win.coord.extracted = _create_mock_document()
    win.coord.state.state = AppState.READY
    win.coord.start()

    stopped_called = []
    monkeypatch.setattr(win, "_stop_worker", lambda timeout_ms=200: stopped_called.append(True))
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args, **kwargs: ("", ""))

    win.on_open()
    assert stopped_called == [True]
    assert win.coord.state.state in (AppState.STOPPED, AppState.IDLE)


def test_menu_actions_disabled_during_translate_and_export(qapp, monkeypatch):
    """action_export_menu (Ctrl+E) and action_translate_menu (Ctrl+T) must be
    disabled during the opposing operation — not just the corner buttons.
    Failing to disable the QActions leaves the keyboard shortcuts active."""
    win = MainWindow()
    win.coord.extracted = _create_mock_document()
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # ── During translate: export menu action must be disabled ──
    win.on_translate_toggle(True)
    assert not win.action_export_menu.isEnabled(), (
        "action_export_menu (Ctrl+E) must be disabled while translate is running"
    )
    # translate menu action itself stays enabled (it becomes the cancel trigger)
    assert win.action_translate_menu.isEnabled()
    win.translation_ctl.cancel_translate()

    # ── During export: translate menu action must be disabled ──
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: ("output.mp3", "MP3 Audio (*.mp3)"),
    )
    dummy_voice = Voice(id="dv", name="Dummy", language="en", engine="piper", available=True)
    win.voices = [dummy_voice]
    win.lang_combo.setCurrentText("en")
    monkeypatch.setattr(win, "_current_voice", lambda: dummy_voice)
    monkeypatch.setattr(win, "_engine_factory_for", lambda v: MagicMock())
    monkeypatch.setattr("readgoblin.ui.workers.ExportAudioWorker.start", lambda self: None)

    win.export_ctl.on_export_audio()
    assert not win.action_translate_menu.isEnabled(), (
        "action_translate_menu (Ctrl+T) must be disabled while export is running"
    )
    win.export_ctl.cancel_export()

    # Both re-enabled after operations complete
    assert win.action_export_menu.isEnabled()
    assert win.action_translate_menu.isEnabled()


def test_cancel_task_button_visibility_during_translate(qapp, monkeypatch):
    """btn_cancel_task must become visible when translation starts and
    hidden again when translation ends (cancel, success, or failure).
    Previously only tested for export — translate path was added later."""
    win = MainWindow()
    win.show()
    win.coord.extracted = _create_mock_document()
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # Initially hidden
    assert not win.btn_cancel_task.isVisible(), "btn_cancel_task must start hidden"

    # Visible when translate starts
    win.on_translate_toggle(True)
    assert win.btn_cancel_task.isVisible(), "btn_cancel_task must show when translate is active"

    # Hidden after cancel
    win.translation_ctl.cancel_translate()
    assert not win.btn_cancel_task.isVisible(), "btn_cancel_task must hide after translate cancel"

    # Visible again on a second run, hidden after _on_translated success
    win.on_translate_toggle(True)
    assert win.btn_cancel_task.isVisible()
    win._on_translated("translated text")
    assert not win.btn_cancel_task.isVisible(), "btn_cancel_task must hide after translate completes"

    # Hidden after failure too
    win.on_translate_toggle(True)
    assert win.btn_cancel_task.isVisible()
    win._on_translate_failed("some error")
    assert not win.btn_cancel_task.isVisible(), "btn_cancel_task must hide after translate fails"


def test_translation_preserves_active_playback_until_complete(qapp, monkeypatch):
    """Verify that initiating translation while playing keeps playing in source language,
    and upon translation completion, switches to target language playback."""
    from readgoblin.speech.base import Voice
    win = MainWindow()
    win.show()
    dummy_v = Voice("mock_es", "Mock Spanish Voice", "es", "dummy", True)
    monkeypatch.setattr(win, "_pick_available", lambda lang: dummy_v)
    monkeypatch.setattr(win, "_current_voice", lambda: dummy_v)
    win.coord.extracted = _create_mock_document()
    win._is_file_document = True
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # Put coordinator in PLAYING state with mock worker
    win.coord.state.state = AppState.PLAYING
    assert win.coord.state.state == AppState.PLAYING
    mock_worker = MagicMock()
    win.playback_ctl.worker = mock_worker
    win._refresh()
    assert win.btn_play_pause.text() == "PAUSE"

    # Click translate corner action
    win.translation_ctl.on_action_translate_clicked()

    # State must remain PLAYING, worker must NOT be stopped
    assert win.coord.state.state == AppState.PLAYING
    assert win.btn_play_pause.text() == "PAUSE"
    assert win.playback_ctl.worker == mock_worker

    # Mock _launch_worker to verify it starts target playback upon translation completion
    launch_called = []
    monkeypatch.setattr(win, "_launch_worker", lambda *a, **kw: launch_called.append(True))

    # When translation finishes, it halts the old worker, switches tab, and launches target playback
    win._on_translated("Texto en español traducido.")
    assert len(launch_called) == 1
    assert win.coord.translate_enabled is True
    assert win.lang_combo.currentText() == "es"

    win.close()


def test_on_open_prompts_and_aborts_if_export_in_progress_and_user_declines(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    win = MainWindow()
    mock_export = MagicMock()
    win.export_ctl.worker = mock_export

    prompt_shown = []
    def mock_question(parent, title, text, buttons, default):
        prompt_shown.append((title, text))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question", mock_question)
    file_dialog_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args, **kwargs: file_dialog_called.append(True))

    win.on_open()

    assert len(prompt_shown) == 1
    assert "Export in Progress" in prompt_shown[0][0]
    assert "audio export is currently in progress" in prompt_shown[0][1]
    assert win.export_ctl.worker is mock_export
    assert not file_dialog_called


def test_on_open_prompts_and_cancels_if_export_in_progress_and_user_accepts(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    win = MainWindow()
    mock_export = MagicMock()
    win.export_ctl.worker = mock_export

    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getOpenFileName",
        lambda *args, **kwargs: ("tests/fixtures/sample.txt", "Text Files"),
    )
    open_path_called = []
    monkeypatch.setattr(win, "open_path", lambda p: open_path_called.append(p))

    win.on_open()

    assert open_path_called == ["tests/fixtures/sample.txt"]


def test_on_open_prompts_and_aborts_if_translate_in_progress_and_user_declines(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    win = MainWindow()
    mock_translate = MagicMock()
    win.translation_ctl.worker = mock_translate

    prompt_shown = []
    def mock_question(parent, title, text, buttons, default):
        prompt_shown.append((title, text))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question", mock_question)
    file_dialog_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args, **kwargs: file_dialog_called.append(True))

    win.on_open()

    assert len(prompt_shown) == 1
    assert "Translation in Progress" in prompt_shown[0][0]
    assert "Document translation is currently in progress" in prompt_shown[0][1]
    assert win.translation_ctl.worker is mock_translate
    assert not file_dialog_called


def test_on_open_does_not_prompt_when_no_active_worker(qapp, monkeypatch):
    """When export or translation has finished, on_open must open directly without prompting."""
    win = MainWindow()
    win.export_ctl.worker = None
    win.translation_ctl.worker = None

    prompt_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question", lambda *args, **kwargs: prompt_called.append(True))
    file_dialog_called = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args, **kwargs: (file_dialog_called.append(True), ("", ""))[1])

    win.on_open()

    assert not prompt_called
    assert file_dialog_called == [True]


def test_stop_translate_worker_disconnects_all_signals(qapp):
    from readgoblin.ui.workers import TranslateWorker
    win = MainWindow()
    tw = TranslateWorker("Hello world")
    win.translation_ctl.worker = tw

    progress_calls = []
    win._on_translate_progress = lambda c, t: progress_calls.append((c, t))
    tw.progress.connect(win._on_translate_progress)

    translated_calls = []
    win._on_translated = lambda txt: translated_calls.append(txt)
    tw.finished_text.connect(win._on_translated)

    failed_calls = []
    win._on_translate_failed = lambda msg: failed_calls.append(msg)
    tw.failed.connect(win._on_translate_failed)

    win.translation_ctl.stop_translate_worker()

    assert win.translation_ctl.worker is None

    # Emitting now must NOT invoke any slots because they are disconnected
    tw.progress.emit(1, 5)
    tw.finished_text.emit("new text")
    tw.failed.emit("fail")

    assert progress_calls == []
    assert translated_calls == []
    assert failed_calls == []


def test_cancel_export_by_opening_new_document(qapp, monkeypatch, fixtures_path):
    """
    Test opening a document, starting audio export, and cancelling it by opening a second document.
    Verifies that the export worker is cleanly terminated, the second document loads completely,
    and UI buttons/badges properly transition to ready.
    """
    win = MainWindow()
    doc1 = _create_mock_document()
    win.coord.extracted = doc1
    win.lbl_name.setText("dummy.txt")

    # Mock voice & save dialog
    dummy_voice = Voice(id="dummy_v", name="Dummy Voice", language="en", engine="piper", available=True)
    win.voices = [dummy_voice]
    win.lang_combo.setCurrentText("en")
    monkeypatch.setattr(win, "_current_voice", lambda: dummy_voice)
    monkeypatch.setattr(win, "_engine_factory_for", lambda v: MagicMock())
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: ("output.mp3", "MP3 Audio (*.mp3)"),
    )
    monkeypatch.setattr("readgoblin.ui.workers.ExportAudioWorker.start", lambda self: None)

    # Start audio export
    win.export_ctl.on_export_audio()
    assert win.export_ctl.worker is not None
    assert win._active_task == "export"

    # Mock confirming cancellation and choosing second document
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
    pdf2_path = fixtures_path / "mock_scientific_article.pdf"
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getOpenFileName", lambda *args, **kwargs: (str(pdf2_path), "All (*)"))

    # User clicks Open Document
    win.on_open()

    # Verify export was cancelled and second doc loaded
    assert win.export_ctl.worker is None
    assert win.lbl_name.text() == "mock_scientific_article.pdf"
    assert win.btn_open.isEnabled()
    assert win.btn_cancel_task.isHidden()
    assert win.coord.state.state == AppState.READY


def test_elided_label_responsiveness_and_no_menu_overlap(qapp):
    """
    Test that long document filenames do not push the top bar layout
    or cause lbl_status and btn_menu to collide/overlap when cancel button is shown.
    Uses deterministic font metrics and cleanup.
    """
    win = MainWindow()
    try:
        win.setFont(QFont("Segoe UI", 9))
        win.resize(1200, 680)
        long_title = "Geometric phases and the Rabi Hamiltonian.pdf"
        win.lbl_name.setText(long_title)

        # Full text retained for API and tooltip set
        assert win.lbl_name.text() == long_title
        assert win.lbl_name.toolTip() == long_title

        # Simulate active translation task (showing cancel button)
        win.btn_clear_doc.show()
        win.btn_cancel_task.show()
        win._start_task_lcd("translate", "TRANSLATING 0%")
        win.show()
        win.centralWidget().layout().activate()
        qapp.processEvents()

        # Verify no overlap between LCD display and Menu button
        lcd_right = win.lbl_status.geometry().right()
        menu_left = win.btn_menu.geometry().left()
        assert lcd_right < menu_left, f"LCD display overlaps Menu button: {lcd_right} >= {menu_left}"
    finally:
        win.close()
        win.deleteLater()


def test_progress_bars_use_clean_spaces_without_shading(qapp):
    """
    Test that loading and export progress bars use clean spaces instead of
    light shade character (░) which causes font height mismatch and ghosting.
    """
    win = MainWindow()

    # Doc load initial text
    win._start_task_lcd("doc_load", "LOADING 0% [        ]")
    assert "░" not in win.lbl_status.text()
    assert "[" in win.lbl_status.text() and "]" in win.lbl_status.text()

    # Doc load update
    bars = 7
    bar_str = "█" * bars + " " * (8 - bars)
    win._update_task_lcd(f"LOADING 87% [{bar_str}]")
    assert win.lbl_status.text() == f"LOADING 87% [{bar_str}]"
    assert "░" not in win.lbl_status.text()

    # Export initial and update
    win._start_task_lcd("export", "EXPORT 0% [        ]")
    assert "░" not in win.lbl_status.text()
    win._update_task_lcd(f"EXPORT 87% [{bar_str}]")
    assert win.lbl_status.text() == f"EXPORT 87% [{bar_str}]"
    assert "░" not in win.lbl_status.text()


def test_translation_re_enabled_after_audio_export_finishes(qapp, monkeypatch, tmp_path):
    """
    Verify that when an audio export finishes successfully, the Translate button and
    menu items are re-enabled, and the Export button restores to its default state.
    """
    win = MainWindow()
    doc = _create_mock_document()
    win.coord.extracted = doc
    win._refresh()

    # Mock translation and voice availability
    monkeypatch.setattr(
        "readgoblin.translation.argos_translator.ArgosTranslator.is_available",
        lambda self: True,
    )
    dummy_v = Voice(id="dummy_es", name="Dummy ES", language="es", engine="piper", available=True)
    monkeypatch.setattr(win, "_current_voice", lambda: dummy_v)
    monkeypatch.setattr(win, "_pick_available", lambda lang: dummy_v)
    win._reset_action_buttons()
    assert win.btn_action_translate.isEnabled() is True

    # Mock file chooser and worker
    out_mp3 = tmp_path / "book.mp3"
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(out_mp3), "MP3 (*.mp3)"),
    )
    monkeypatch.setattr("readgoblin.ui.workers.ExportAudioWorker.start", lambda self: None)
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.information", lambda *args, **kwargs: None)

    # Start audio export
    win.export_ctl.on_export_audio()
    assert win.export_ctl.worker is not None
    assert win._active_task == "export"
    assert win.btn_action_translate.isEnabled() is False
    assert win.btn_action_export.text() == "✕ Cancel Export"

    # Simulate export worker finishing
    win.export_ctl.worker.export_finished.emit(str(out_mp3))

    # Verify completion badge shows EXPORT DONE
    assert win.lbl_status.text() == "EXPORT DONE"
    assert win.export_ctl.worker is None
    assert win.btn_action_translate.isEnabled() is True
    assert win.btn_action_export.text() == "💾 Export MP3"
    assert win.btn_action_export.objectName() == "btn_corner_action"

    # Stop task LCD to simulate completion timeout
    win._stop_task_lcd()
    assert win._active_task is None
    assert "LOADED" in win.lbl_status.text()

def test_modal_guard_coverage_with_subclasses(qapp):
    """Verify that custom QDialog subclasses and QMessageBox instances do not block execution."""
    class CustomModalDialog(QDialog):
        def __init__(self, parent=None):
            super().__init__(parent)

    dlg = CustomModalDialog()
    res_dlg = dlg.exec()
    assert res_dlg == 0

    mb = QMessageBox()
    mb.setText("Sample message")
    res_mb = mb.exec()
    assert res_mb == int(QMessageBox.StandardButton.Ok)



def test_translate_button_follows_models_installed_after_startup(qapp, monkeypatch, tmp_path):
    """Models installed by the first-run wizard enable Translate as soon as a document is opened."""
    from readgoblin.translation.argos_translator import ArgosTranslator

    installed = {"en-es": False}
    monkeypatch.setattr(
        ArgosTranslator, "is_available", lambda self: installed.get(f"{self.source_lang}-{self.target_lang}", False)
    )
    monkeypatch.setattr(
        "readgoblin.ui.controllers.translation_controller.get_secondary_language", lambda: "es"
    )
    win = MainWindow()
    try:
        assert win.btn_action_translate.isEnabled() is False  # no model when the app starts

        installed["en-es"] = True  # the wizard installs English -> Spanish
        doc = tmp_path / "notes.txt"
        doc.write_text("This is a short English text that the reader can translate. " * 5, encoding="utf-8")
        win.open_path(str(doc), sync=True)

        assert win.btn_action_translate.isEnabled() is True
        assert win.action_translate_menu.isEnabled() is True
        assert win.btn_action_translate.text() == "🌐 Translate EN→ES"
    finally:
        win.close()
        win.deleteLater()


def test_first_run_wizard_refreshes_the_translate_button(qapp, monkeypatch):
    """Closing the first-run wizard re-checks the installed translation models."""
    from readgoblin.translation.argos_translator import ArgosTranslator

    installed = {"value": False}
    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: installed["value"])
    win = MainWindow()
    try:
        assert win.btn_action_translate.isEnabled() is False

        def fake_exec(dialog):
            installed["value"] = True  # models installed while the wizard was open
            return 0  # closed with "Setup Later"

        monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.FirstRunSetupDialog.exec", fake_exec)
        monkeypatch.setattr(win, "skip_first_run_check", False)
        monkeypatch.setattr(
            "readgoblin.speech.voices.scan_piper_dir", lambda d: []
        )
        monkeypatch.setattr("readgoblin.speech.voices.scan_onnx_dir", lambda d: [])
        win._check_first_run_setup()

        assert win.btn_action_translate.isEnabled() is True
    finally:
        win.close()
        win.deleteLater()
