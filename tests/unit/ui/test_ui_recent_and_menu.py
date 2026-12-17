"""
Unit tests for QMenuBar, Recent Files management with Clear History, and UI layout cleanup.
"""

from pathlib import Path
from unittest.mock import MagicMock
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from readgoblin.app.state import AppState
from readgoblin.document.base import Document, DocumentFormat, DocumentStatus, ExtractedDocument
from readgoblin.speech.base import Voice
from readgoblin.ui.main_window import MainWindow


def test_menu_bar_structure(qapp):
    win = MainWindow()
    menubar = win.menuBar()
    assert menubar is not None
    assert menubar.isHidden()

    assert hasattr(win, "btn_menu")
    assert win.btn_menu.menu() is not None
    assert win.btn_menu.menu() == win.main_menu

    popup_titles = [a.text() for a in win.main_menu.actions()]
    assert any("Open" in t or "File" in t for t in popup_titles)
    assert any("Voices" in t for t in popup_titles)
    assert any("Translate" in t for t in popup_titles)
    # View and Keyboard Shortcuts moved to Settings; their keyboard shortcuts stay on the window.
    assert not any("View" in t for t in popup_titles)
    assert not any("Shortcuts" in t for t in popup_titles)
    window_shortcuts = {a.shortcut().toString() for a in win.actions()}
    assert {"Ctrl+M", "F1"} <= window_shortcuts
    assert win.action_theme in win.actions()
    assert any("About" in t for t in popup_titles)
    assert not any("GitHub" in t for t in popup_titles)

    assert hasattr(win, "action_open")
    assert hasattr(win, "action_export_menu")
    assert hasattr(win, "action_translate_menu")
    assert hasattr(win, "menu_recent")


def test_recent_files_management(qapp, tmp_path):
    win = MainWindow()
    win._clear_recent_files()
    assert win._load_recent_files() == []

    # Check empty indicator in submenu
    actions = [a.text() for a in win.menu_recent.actions()]
    assert any("No recent documents" in a for a in actions)

    # Create dummy files
    f1 = tmp_path / "paper1.pdf"
    f1.write_text("dummy")
    f2 = tmp_path / "paper2.txt"
    f2.write_text("dummy")

    win._save_recent_file(str(f1))
    win._save_recent_file(str(f2))

    loaded = win._load_recent_files()
    assert len(loaded) == 2
    assert str(f2.resolve()) == loaded[0]

    # Check menu contains items and clear action
    actions = [a.text() for a in win.menu_recent.actions()]
    assert any("paper2.txt" in a for a in actions)
    assert any("paper1.pdf" in a for a in actions)
    assert any("Clear History" in a for a in actions)

    # Test clear history also wipes log file
    from readgoblin.app.logging_config import get_log_dir

    log_file = get_log_dir() / "app.log"
    log_file.write_text("dummy log content\n", encoding="utf-8")
    assert log_file.stat().st_size > 0

    win._clear_recent_files()
    assert win._load_recent_files() == []
    actions_after = [a.text() for a in win.menu_recent.actions()]
    assert any("No recent documents" in a for a in actions_after)
    assert log_file.stat().st_size == 0


def test_export_and_translate_removed_from_central_layouts(qapp):
    win = MainWindow()
    # Check that btn_export and btn_theme are not added to the top layout
    top_layout = win.header_deck.layout()
    top_widgets = [top_layout.itemAt(i).widget() for i in range(top_layout.count()) if top_layout.itemAt(i).widget()]
    assert win.btn_export not in top_widgets
    assert win.btn_theme not in top_widgets
    assert win.btn_open in top_widgets

    # Check that chk_translate is not added to the mid layout
    mid_layout = win.controls_deck.layout().itemAt(1).layout()
    mid_widgets = [mid_layout.itemAt(i).widget() for i in range(mid_layout.count()) if mid_layout.itemAt(i).widget()]
    assert win.chk_translate not in mid_widgets

    # Check that preview corner widget does not contain corner_action_bar
    assert not win.corner_action_bar.isVisible() or win.preview.cornerWidget() != win.corner_action_bar


def test_theme_menu_action_toggle(qapp):
    win = MainWindow()
    assert "Light Mode" in win.action_theme.text()
    win.action_theme.trigger()
    assert "Dark Mode" in win.action_theme.text()
    win.action_theme.trigger()
    assert "Light Mode" in win.action_theme.text()


def test_translate_menu_action_sync(qapp):
    win = MainWindow()
    assert win.action_translate_menu.isCheckable() is False

    clicked = []
    win._on_action_translate_clicked = lambda: clicked.append(True)
    win.action_translate_menu.trigger()
    assert len(clicked) == 1


def test_dialog_helpers(qapp, monkeypatch):
    win = MainWindow()
    msgbox_calls = []
    def _mock_exec(self):
        msgbox_calls.append(True)
        msgbox_icons.append(self.icon())

    msgbox_icons = []
    url_calls = []
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.exec", _mock_exec)
    monkeypatch.setattr("PySide6.QtGui.QDesktopServices.openUrl", lambda url: url_calls.append(url.toString()))
    from readgoblin.ui.settings_dialog import SettingsDialog

    settings_tabs = []
    monkeypatch.setattr(SettingsDialog, "exec", lambda self: settings_tabs.append(self.tabs.tabText(self.tabs.currentIndex())) or 0)

    win._show_shortcuts_dialog()
    win._show_about_dialog()
    win._open_github_repo()
    win._open_voices_folder()

    # Shortcuts (F1) opens Settings on its Keyboard Shortcuts tab; About is a modal message box (not a URL)
    assert settings_tabs == ["Keyboard Shortcuts"]
    assert len(msgbox_calls) == 1, f"Expected 1 QMessageBox.exec call, got {len(msgbox_calls)}"
    # GitHub and voices-folder must open URLs via the OS, not message boxes
    assert len(url_calls) == 2, f"Expected 2 openUrl calls, got {len(url_calls)}"
    assert any("github" in u.lower() for u in url_calls), "GitHub URL not opened"
    assert any("voices" in u.lower() or "file" in u.lower() for u in url_calls), "Voices folder URL not opened"


def test_about_dialog_renders_current_version(qapp, monkeypatch):
    from readgoblin import __version__
    win = MainWindow()
    dialog_texts = []
    dialog_titles = []

    def _mock_exec(self):
        dialog_texts.append(self.text())
        dialog_titles.append(self.windowTitle())
        return 0

    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.exec", _mock_exec)
    win._show_about_dialog()
    assert len(dialog_texts) == 1, "Expected About dialog to open"
    assert dialog_titles[0] == "About ReadGoblin"
    assert f"<b>Version:</b> {__version__} (Goblin Edition)" in dialog_texts[0]


def test_right_aligned_menu_geometry(qapp):
    from readgoblin.ui.main_window import RightAlignedMenu
    win = MainWindow()
    assert isinstance(win.main_menu, RightAlignedMenu)
    assert win.main_menu._anchor_widget == win.btn_menu

    # Simulate showEvent
    win.show()
    win.btn_menu.show()
    win.main_menu.show()
    expected_right = win.btn_menu.mapToGlobal(win.btn_menu.rect().topRight()).x()
    # Right edge of the menu should be within 10px of the button's right edge
    menu_right = win.main_menu.pos().x() + win.main_menu.sizeHint().width()
    assert abs(menu_right - expected_right) <= 15
    win.main_menu.close()
    win.close()


def test_update_lcd_compatibility_helper(qapp):
    """MainWindow._update_lcd() must update the task LCD text safely without raising AttributeError."""
    win = MainWindow()
    win._start_task_lcd("test_task", "INITIAL")
    assert win._task_status_text == "INITIAL"

    # Calling _update_lcd with text
    win._update_lcd("NEW TEXT")
    assert win._task_status_text == "NEW TEXT"
    win.close()


def test_engine_factory_for_export_isolates_engine(qapp, monkeypatch):
    """_engine_factory_for with for_export=True must create a new unshared SherpaEngine."""
    from unittest.mock import MagicMock
    from readgoblin.speech.base import Voice

    win = MainWindow()
    mock_sherpa_cls = MagicMock()
    mock_instance_playback = MagicMock()
    mock_instance_playback._model_path = "mock/model"
    mock_instance_export = MagicMock()
    mock_instance_export._model_path = "mock/model"
    mock_sherpa_cls.side_effect = [mock_instance_playback, mock_instance_export]

    monkeypatch.setattr("readgoblin.speech.sherpa_engine.SherpaEngine", mock_sherpa_cls)

    voice = Voice(id="mock/model", name="Mock Sherpa", language="en", engine="sherpa")

    # Playback factory caches instance
    factory_play = win._engine_factory_for(voice, for_export=False)
    engine_play_1 = factory_play()
    engine_play_2 = factory_play()
    assert engine_play_1 is engine_play_2

    # Export factory creates an isolated instance
    factory_export = win._engine_factory_for(voice, for_export=True)
    engine_export = factory_export()
    assert engine_export is not engine_play_1
    win.close()


def test_voice_download_completed_while_playing_preserves_current_voice(qapp, monkeypatch):
    """When a voice download finishes during active playback, the current voice must not be switched."""
    from unittest.mock import MagicMock
    from readgoblin.app.state import AppState
    from readgoblin.speech.base import Voice

    v1 = Voice(id="voices/voice1.onnx", name="Voice 1", language="en", engine="piper", available=True)
    v2 = Voice(id="voices/voice2.onnx", name="Voice 2", language="en", engine="piper", available=True)
    new_v = Voice(id="voices/new_voice.onnx", name="New Voice", language="en", engine="piper", available=True)

    current_disk_voices = [v1, v2]
    monkeypatch.setattr("readgoblin.ui.main_window.scan_piper_dir", lambda: current_disk_voices)
    monkeypatch.setattr("readgoblin.ui.main_window.list_all_voices", lambda *args, **kwargs: [])

    win = MainWindow()
    win.lang_combo.setCurrentText("en")
    win._refresh_voices()
    win.voice_combo.setCurrentIndex(0)
    initial_voice = win.voice_combo.currentData()
    assert initial_voice is not None
    assert initial_voice.id == v1.id

    # 1. Simulate download completed while in AppState.PLAYING
    win.coord.state.transition(AppState.READY)
    win.coord.state.transition(AppState.PLAYING)
    current_disk_voices.append(new_v)  # new voice now on disk

    win._on_voice_download_completed("new_voice", True, "")

    # Playback must NOT have switched voices
    current_during_play = win.voice_combo.currentData()
    assert current_during_play is not None
    assert current_during_play.id == v1.id, "Voice should remain v1 while playing"

    # 2. Simulate download completed while in AppState.IDLE / STOPPED
    win.coord.state.transition(AppState.STOPPED)
    win.coord.state.transition(AppState.READY)
    win.coord.state.transition(AppState.IDLE)

    win._on_voice_download_completed("new_voice", True, "")

    # When idle, the newly downloaded voice should be selected
    current_idle = win.voice_combo.currentData()
    assert current_idle is not None
    assert current_idle.id == new_v.id, "Newly downloaded voice should be selected when idle"
    win.close()


def test_tab_switch_syncs_language_and_voice(qapp, monkeypatch):
    """Verify switching tabs updates translation mode, language dropdown, and voice."""
    import pathlib
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow

    v_en = Voice(id="voices/amy.onnx", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="voices/claude.onnx", name="Claude", language="es", engine="piper", available=True)
    monkeypatch.setattr("readgoblin.ui.main_window.scan_piper_dir", lambda: [v_en, v_es])
    monkeypatch.setattr("readgoblin.ui.main_window.list_all_voices", lambda *args, **kwargs: [])

    win = MainWindow()
    doc = Document(path=pathlib.Path("test.txt"), name="test.txt", format=DocumentFormat.TXT, size_bytes=100)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="Hello world.",
        cleaned_text="Hello world.",
        paragraphs=["Hello world."],
        headings=[],
        heading_chunks=[],
        reading_order=[],
        warnings=[],
        detected_language="en",
        selected_language="es",
        translated_text="Hola mundo.",
    )
    win.preview.set_original_text("Hello world.")
    win.preview.set_translated_text("Hola mundo.", target_lang="es")

    # Currently on translated tab
    assert win.preview.currentWidget() == win.preview.translated_edit
    assert win.coord.translate_enabled is True
    assert win.lang_combo.currentText() == "es"
    assert win.voice_combo.currentData().language == "es"

    # Switch to Original tab
    win.preview.setCurrentWidget(win.preview.original_edit)
    assert win.coord.translate_enabled is False
    assert win.lang_combo.currentText() == "en"
    assert win.voice_combo.currentData().language == "en"

    # Switch back to Translated tab
    win.preview.setCurrentWidget(win.preview.translated_edit)
    assert win.coord.translate_enabled is True
    assert win.lang_combo.currentText() == "es"
    assert win.voice_combo.currentData().language == "es"
    win.close()


def test_double_click_reads_correct_language_and_voice(qapp, monkeypatch):
    """Verify double-clicking a word in English tab reads English, and in Spanish tab reads Spanish."""
    import pathlib
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow

    v_en = Voice(id="voices/amy.onnx", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="voices/claude.onnx", name="Claude", language="es", engine="piper", available=True)
    monkeypatch.setattr("readgoblin.ui.main_window.scan_piper_dir", lambda: [v_en, v_es])
    monkeypatch.setattr("readgoblin.ui.main_window.list_all_voices", lambda *args, **kwargs: [])

    launched_workers = []

    def mock_launch_worker(voice, start_phrase_idx=0, start_word_idx=0):
        launched_workers.append((voice, start_phrase_idx, start_word_idx))
        return True

    win = MainWindow()
    win._is_file_document = True
    monkeypatch.setattr(win, "_launch_worker", mock_launch_worker)

    from readgoblin.app.state import AppState

    doc = Document(path=pathlib.Path("test.txt"), name="test.txt", format=DocumentFormat.TXT, size_bytes=100)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="The quick brown fox jumps over the lazy dog.",
        cleaned_text="The quick brown fox jumps over the lazy dog.",
        paragraphs=["The quick brown fox jumps over the lazy dog."],
        headings=[],
        heading_chunks=[],
        reading_order=[],
        warnings=[],
        detected_language="en",
        selected_language="es",
        translated_text="El rapido zorro marron salta sobre el perro perezoso.",
    )
    win.coord.state.transition(AppState.READY)
    win.preview.set_original_text("The quick brown fox jumps over the lazy dog.")
    win.preview.set_translated_text("El rapido zorro marron salta sobre el perro perezoso.", target_lang="es")

    # 1. On translated tab: seek to phrase (double-click simulation)
    win.preview.setCurrentWidget(win.preview.translated_edit)
    win.seek_to_phrase(0, 0, 2)
    assert len(launched_workers) == 1
    voice_used, p_idx, w_idx = launched_workers[-1]
    assert voice_used.language == "es"
    assert win.coord.translate_enabled is True

    # 2. Switch to English tab: double-click simulation
    win.preview.setCurrentWidget(win.preview.original_edit)
    win.seek_to_phrase(0, 0, 3)
    assert len(launched_workers) == 2
    voice_used, p_idx, w_idx = launched_workers[-1]
    assert voice_used.language == "en"
    assert win.coord.translate_enabled is False
    assert win.lang_combo.currentText() == "en"

    win.close()


def test_export_isolation_during_tab_switch_and_playback(qapp, monkeypatch):
    """Verify background audio export is not corrupted or cancelled when user switches tabs and plays audio."""
    import pathlib
    from unittest.mock import MagicMock
    from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow

    v_en = Voice(id="voices/amy.onnx", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="voices/claude.onnx", name="Claude", language="es", engine="piper", available=True)
    monkeypatch.setattr("readgoblin.ui.main_window.scan_piper_dir", lambda: [v_en, v_es])
    monkeypatch.setattr("readgoblin.ui.main_window.list_all_voices", lambda *args, **kwargs: [])

    win = MainWindow()
    doc = Document(path=pathlib.Path("test.txt"), name="test.txt", format=DocumentFormat.TXT, size_bytes=100)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="English text here.",
        cleaned_text="English text here.",
        paragraphs=["English text here."],
        headings=[],
        heading_chunks=[],
        reading_order=[],
        warnings=[],
        detected_language="en",
        selected_language="es",
        translated_text="Texto en español aquí.",
    )
    win.preview.set_original_text("English text here.")
    win.preview.set_translated_text("Texto en español aquí.", target_lang="es")

    # Simulate active Spanish export worker
    mock_export_worker = MagicMock()
    mock_export_worker.voice = v_es
    mock_export_worker.chunks = ["Texto en español aquí."]
    win.export_ctl.worker = mock_export_worker
    win.btn_action_export.setText("✕ Cancel Export")
    win.btn_action_translate.setEnabled(False)

    # User switches tab to English
    win.preview.setCurrentWidget(win.preview.original_edit)

    # Background export must remain untouched
    assert win.export_ctl.worker is mock_export_worker
    assert win.btn_action_export.text() == "✕ Cancel Export"
    assert win.btn_action_translate.isEnabled() is False

    # English tab state updated
    assert win.coord.translate_enabled is False
    assert win.lang_combo.currentText() == "en"

    # User starts playback in English
    monkeypatch.setattr(win, "_launch_worker", lambda voice, start_phrase_idx=0, start_word_idx=0: True)
    win.on_start()

    # Background export still completely untouched
    assert win.export_ctl.worker is mock_export_worker
    assert win.btn_action_export.text() == "✕ Cancel Export"
    assert win.btn_action_translate.isEnabled() is False

    win.close()


def test_translation_completion_with_plain_text_tab_active(qapp, monkeypatch):
    """
    Regression test for BUG-036 / user issue:
    When plain text view is active and translation reaches 100%:
    - The translated tab MUST appear and become active.
    - The corner translate button MUST reset from '✕ Cancel Translate' back to '🌐 Translate ...'.
    - Language combo MUST switch to 'es'.
    - Reading position and chunks MUST sync properly.
    """
    win = MainWindow()
    win.show()
    v_en = Voice(id="v_en", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="v_es", name="Elena", language="es", engine="piper", available=True)
    win.voices = [v_en, v_es]
    win.lang_combo.setCurrentText("en")

    doc = Document(
        path=Path("doc.txt"),
        name="doc.txt",
        format=DocumentFormat.TXT,
        size_bytes=100,
        status=DocumentStatus.PENDING,
    )
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="Quantum parity theorem is proven here.",
        cleaned_text="Quantum parity theorem is proven here.",
        paragraphs=["Quantum parity theorem is proven here."],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language="en",
        selected_language="en",
    )
    win.preview.set_original_text("Quantum parity theorem is proven here.")
    win.preview.setCurrentWidget(win.preview.original_edit)

    # Mock translation worker without spawning thread
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # 1. User starts translation
    win.on_translate_toggle(True)
    assert win.translation_ctl.worker is not None
    assert win.btn_action_translate.text() == "✕ Cancel Translate"

    # User clicks tab or plain text while it translates
    win.preview.setCurrentWidget(win.preview.original_edit)
    # The running worker must not be disturbed
    assert win.translation_ctl.worker is not None

    # 2. Worker completes with Spanish text
    spanish_text = "El teorema de paridad cuántica se demuestra aquí."
    win._on_translated(spanish_text)

    # Corner button MUST be reset from Cancel back to normal
    assert "Cancel" not in win.btn_action_translate.text()
    assert win.btn_action_translate.text().startswith("🌐 Translate")
    assert win.btn_action_translate.isEnabled() is True

    # Translated tab MUST exist in preview and be the active widget
    assert win.preview.indexOf(win.preview.translated_edit) != -1
    assert win.preview.currentWidget() == win.preview.translated_edit
    assert win.preview.translated_edit.toPlainText().strip() == spanish_text

    # Coordinator and language combo MUST be updated to Spanish
    assert win.coord.translate_enabled is True
    assert win.coord.extracted.translated_text == spanish_text
    assert win.lang_combo.currentText() == "es"

    # Switching back to Original tab switches language back to 'en'
    win.preview.setCurrentWidget(win.preview.original_edit)
    assert win.coord.translate_enabled is False
    assert win.lang_combo.currentText() == "en"

    # Switching back to Translated tab switches language back to 'es'
    win.preview.setCurrentWidget(win.preview.translated_edit)
    assert win.coord.translate_enabled is True
    assert win.lang_combo.currentText() == "es"

    win.close()


def test_non_blocking_translation_playback_lifecycle(qapp, monkeypatch):
    """
    Verify complete translation lifecycle during active playback:
    1. Initiating translation while playing does NOT pause audio.
    2. Cancelling translation while playing does NOT stop audio.
    3. Translation completion (100%) halts source audio, switches to translated tab,
       and automatically starts speech in target language with target voice.
    """
    win = MainWindow()
    win.show()
    v_en = Voice(id="v_en", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="v_es", name="Elena", language="es", engine="piper", available=True)
    win.voices = [v_en, v_es]
    win.lang_combo.setCurrentText("en")
    win._is_file_document = True

    doc = Document(path=Path("doc.txt"), name="doc.txt", format=DocumentFormat.TXT, size_bytes=100)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="English paragraphs.",
        cleaned_text="English paragraphs.",
        paragraphs=["English paragraphs."],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language="en",
        selected_language="en",
    )
    win.preview.set_original_text("English paragraphs.")

    # 1. Active playback
    win.coord.state.state = AppState.PLAYING
    win.playback_ctl.worker = MagicMock()
    launched_voices = []
    monkeypatch.setattr(win, "_launch_worker", lambda voice, *a, **kw: launched_voices.append(voice))
    monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker.start", lambda self: None)

    # Start translate while playing -> audio continues
    win.on_translate_toggle(True)
    assert win.translation_ctl.worker is not None
    assert win.coord.state.state == AppState.PLAYING
    assert getattr(win, "_was_playing_before_translate", False) is True

    # 2. Cancel translate while playing -> worker cleared, audio still playing
    win.translation_ctl.cancel_translate()
    assert win.translation_ctl.worker is None
    assert win.coord.state.state == AppState.PLAYING

    # 3. Re-start translate and simulate completion
    win.on_translate_toggle(True)
    win._on_translated("Párrafos en español.")

    assert len(launched_voices) == 1
    assert launched_voices[0].language == "es"
    assert win.preview.currentWidget() == win.preview.translated_edit
    assert win.lang_combo.currentText() == "es"
    assert win.coord.translate_enabled is True

    win.close()


def test_tab_navigation_idle_return_and_handover_flow(qapp, monkeypatch):
    """
    Verify complete tab navigation lifecycle during playback:
    1. Switching tabs does NOT pause playback, leaves language intact, and starts 7s return timer.
    2. Manual return to playback tab cancels the timer.
    3. Switching away and idling until timeout restores view to active playback tab.
    4. Double-clicking on foreign tab cancels timer, adopts tab as playback source,
       and launches target language speech.
    """
    win = MainWindow()
    win.show()
    v_en = Voice(id="v_en", name="Amy", language="en", engine="piper", available=True)
    v_es = Voice(id="v_es", name="Elena", language="es", engine="piper", available=True)
    win.voices = [v_en, v_es]
    win.lang_combo.setCurrentText("en")
    win._is_file_document = True

    doc = Document(path=Path("doc.txt"), name="doc.txt", format=DocumentFormat.TXT, size_bytes=50)
    win.coord.extracted = ExtractedDocument(
        document=doc,
        original_text="English chunk.",
        cleaned_text="English chunk.",
        paragraphs=["English chunk."],
        headings=[],
        heading_chunks=[],
        reading_order=[0],
        warnings=[],
        detected_language="en",
        selected_language="en",
        translated_text="Párrafo en español.",
    )
    win.preview.set_original_text("English chunk.")
    win.preview.set_translated_text("Párrafo en español.", target_lang="es")

    # Start playback on English tab
    win.preview.setCurrentWidget(win.preview.original_edit)
    win.coord.translate_enabled = False
    win.coord.state.state = AppState.PLAYING
    win._playback_source_widget = win.preview.original_edit
    win.preview.playback_source = win.preview.original_edit

    # 1. Switch to Spanish tab: audio keeps playing, timer starts
    win.preview.setCurrentWidget(win.preview.translated_edit)
    assert win.coord.state.state == AppState.PLAYING
    assert win.coord.translate_enabled is False
    assert win.lang_combo.currentText() == "en"
    assert win._tab_auto_return_timer.isActive() is True

    # 2. Return to English tab manually: timer cancels
    win.preview.setCurrentWidget(win.preview.original_edit)
    assert win._tab_auto_return_timer.isActive() is False

    # 3. Switch to Spanish tab and let timeout expire: restores to English tab
    win.preview.setCurrentWidget(win.preview.translated_edit)
    assert win._tab_auto_return_timer.isActive() is True
    win._on_tab_auto_return_timeout()
    assert win.preview.currentWidget() == win.preview.original_edit

    # 4. Explicit handover: switch to Spanish tab and double-click
    win.preview.setCurrentWidget(win.preview.translated_edit)
    assert win._tab_auto_return_timer.isActive() is True

    launched_voices = []
    monkeypatch.setattr(win, "_launch_worker", lambda voice, *a, **kw: launched_voices.append(voice))

    win.seek_to_phrase(0, 0, 0)
    assert win._tab_auto_return_timer.isActive() is False
    assert win._playback_source_widget == win.preview.translated_edit
    assert win.preview.playback_source == win.preview.translated_edit
    assert win.coord.translate_enabled is True
    assert win.lang_combo.currentText() == "es"
    assert len(launched_voices) == 1
    assert launched_voices[0].language == "es"

    win.close()

def test_translation_opt_out_disabled_when_model_unavailable(qapp, monkeypatch):
    """
    Opt-out test: When translation models are not installed (is_available=False),
    the Translate corner button and menu item are disabled with explanatory tooltips.
    """
    from readgoblin.translation.argos_translator import ArgosTranslator

    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: False)
    win = MainWindow()
    try:
        win._reset_action_buttons()
        assert win.btn_action_translate.isEnabled() is False
        assert "No translation model installed" in win.btn_action_translate.toolTip()
        assert win.action_translate_menu.isEnabled() is False
        assert "No translation model installed" in win.action_translate_menu.toolTip()
    finally:
        win.close()
        win.deleteLater()


def test_translation_opt_out_prompts_model_manager_on_attempt(qapp, monkeypatch):
    """
    Opt-out test: When user attempts translation without models installed,
    prompt_download_translation_model is invoked without blocking the UI.
    """
    from readgoblin.translation.argos_translator import ArgosTranslator

    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: False)
    win = MainWindow()
    try:
        doc = Document(path=Path("sample.txt"), name="sample.txt", format=DocumentFormat.TXT, size_bytes=100)
        win.coord.extracted = ExtractedDocument(
            document=doc,
            original_text="English sample text.",
            cleaned_text="English sample text.",
            paragraphs=["English sample text."],
            headings=[],
            heading_chunks=[],
            reading_order=[0],
            warnings=[],
            detected_language="en",
            selected_language="en",
            translated_text=None,
        )

        prompt_called = []
        monkeypatch.setattr(
            win.translation_ctl,
            "prompt_download_translation_model",
            lambda: prompt_called.append(True),
        )

        # Trigger action translate click
        win.translation_ctl.on_action_translate_clicked()
        assert len(prompt_called) == 1
    finally:
        win.close()
        win.deleteLater()


def test_translation_opt_out_dynamic_recovery(qapp, monkeypatch):
    """
    Opt-out test: When models are initially absent but subsequently installed/detected,
    triggering on_translation_models_updated re-enables Translate controls.
    """
    from readgoblin.translation.argos_translator import ArgosTranslator

    model_installed = [False]
    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: model_installed[0])

    win = MainWindow()
    try:
        win._reset_action_buttons()
        assert win.btn_action_translate.isEnabled() is False

        # Simulate model installation finishing
        model_installed[0] = True
        win.translation_ctl.on_translation_models_updated()

        assert win.btn_action_translate.isEnabled() is True
        assert win.action_translate_menu.isEnabled() is True
        assert "Translate document" in win.btn_action_translate.toolTip()
    finally:
        win.close()
        win.deleteLater()



def test_elide_middle_keeps_start_and_extension():
    from readgoblin.ui.controllers.menu_controller import elide_middle

    assert elide_middle("short.pdf", 60) == "short.pdf"
    name = "A very long document title about nonlinear interferometers and more - final version.pdf"
    short = elide_middle(name, 60)
    assert len(short) <= 60
    assert short.startswith("A very long document")
    assert short.endswith("version.pdf")
    assert "…" in short


def test_recent_menu_shortens_long_names_and_shows_the_full_path_on_hover(qapp, tmp_path):
    from readgoblin.ui.controllers.menu_controller import RECENT_NAME_MAX_CHARS

    win = MainWindow()
    long_file = tmp_path / ("Long title " * 12 + "& appendix.pdf")
    long_file.write_text("dummy")
    win._save_recent_file(str(long_file))

    action = next(a for a in win.menu_recent.actions() if a.text().startswith("1. "))
    label = action.text()[len("1. "):]
    assert len(label.replace("&&", "&")) <= RECENT_NAME_MAX_CHARS
    assert label.endswith("appendix.pdf")
    assert action.toolTip() == str(long_file.resolve())
    assert win.menu_recent.toolTipsVisible()
    win.close()


def test_recent_menu_shows_an_ampersand_instead_of_a_shortcut(qapp, tmp_path):
    win = MainWindow()
    f = tmp_path / "Smith & Jones.pdf"
    f.write_text("dummy")
    win._save_recent_file(str(f))
    action = next(a for a in win.menu_recent.actions() if a.text().startswith("1. "))
    assert action.text() == "1. Smith && Jones.pdf"  # '&&' is drawn as a single '&'
    win.close()


def test_about_mascot_is_rendered_at_the_screen_scale(qapp, monkeypatch):
    """The About goblin is drawn from the SVG at the window's pixel ratio, so it stays sharp at 125-200 %."""
    from PySide6.QtWidgets import QMessageBox

    from readgoblin.ui.controllers import menu_controller

    win = MainWindow()
    path = win._mascot_normal_path
    if not (path and path.exists()):
        win.close()
        return
    sharp = menu_controller._svg_pixmap(path, 48, 2.0)
    assert (sharp.width(), sharp.devicePixelRatio()) == (96, 2.0)  # 48 logical px drawn with 96 real px

    ratios = []
    real = menu_controller._svg_pixmap
    monkeypatch.setattr(menu_controller, "_svg_pixmap", lambda p, size, ratio: ratios.append((size, ratio)) or real(p, size, ratio))
    monkeypatch.setattr(win, "devicePixelRatioF", lambda: 1.5)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    win._show_about_dialog()
    assert ratios == [(48, 1.5)]
    win.close()
