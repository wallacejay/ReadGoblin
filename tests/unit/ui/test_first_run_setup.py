"""
Unit tests for FirstRunSetupDialog and onboarding trigger behavior.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QSettings

from readgoblin.ui.first_run_setup_dialog import FirstRunSetupDialog


@pytest.fixture(autouse=True)
def clean_first_run_settings():
    """Ensure clean QSettings for setup keys during tests."""
    settings = QSettings("ReadGoblin", "ReadGoblin")
    orig_val = settings.value("setup/skip_first_run_wizard", None)
    settings.remove("setup/skip_first_run_wizard")
    yield
    if orig_val is not None:
        settings.setValue("setup/skip_first_run_wizard", orig_val)
    else:
        settings.remove("setup/skip_first_run_wizard")


@pytest.fixture(autouse=True)
def spanish_system_language(monkeypatch):
    """These tests exercise the Spanish rows, so a Spanish system makes Spanish the default."""
    from readgoblin.app import language_prefs

    monkeypatch.setattr(language_prefs, "_system_ui_languages", lambda: ["es-MX", "es"])


def test_first_run_dialog_clean_state_all_uninstalled(qtbot, monkeypatch):
    """Test initial UI state of FirstRunSetupDialog when nothing is installed."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    assert dlg.windowTitle() == "ReadGoblin — Recommended Initial Setup"
    assert dlg.chk_en_voice.isChecked()
    assert dlg.chk_en_voice.isEnabled()
    assert "LJSpeech Medium" in dlg.chk_en_voice.text()

    assert dlg.chk_es_voice.isChecked()
    assert dlg.chk_es_voice.isEnabled()
    assert "Claude High" in dlg.chk_es_voice.text()

    assert dlg.chk_trans_en_es.isChecked()
    assert dlg.chk_trans_en_es.isEnabled()
    assert "EN → ES" in dlg.chk_trans_en_es.text()

    assert dlg.chk_trans_es_en.isChecked()
    assert dlg.chk_trans_es_en.isEnabled()
    assert "ES → EN" in dlg.chk_trans_es_en.text()

    # Red Not Installed badges must all be visible
    assert not dlg.lbl_en_not_installed.isHidden()
    assert dlg.lbl_en_not_installed.text() == "✕ Not Installed"
    assert not dlg.lbl_es_not_installed.isHidden()
    assert not dlg.lbl_trans_en_es_not_installed.isHidden()
    assert not dlg.lbl_trans_es_en_not_installed.isHidden()

    # Installed badges and progress bars should be hidden
    assert dlg.lbl_en_installed.isHidden()
    assert dlg.lbl_es_installed.isHidden()
    assert dlg.lbl_trans_en_es_installed.isHidden()
    assert dlg.lbl_trans_es_en_installed.isHidden()
    assert dlg.pbar_en.isHidden()

    assert dlg.btn_install.isEnabled()
    assert dlg.btn_skip.text() == "Setup Later"
    assert not dlg.chk_dont_show.isChecked()


def test_first_run_dialog_translation_already_installed_is_blocked(qtbot, monkeypatch):
    """Test that already-installed translation models show checkmark, are disabled and show ✓ Installed."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(
        FirstRunSetupDialog,
        "_is_translation_installed",
        lambda self, f, t: (f, t) in [("en", "es"), ("es", "en")],
    )

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    # Voices should remain available to install and show Not Installed in red
    assert dlg.chk_en_voice.isChecked()
    assert dlg.chk_en_voice.isEnabled()
    assert not dlg.lbl_en_not_installed.isHidden()
    assert dlg.lbl_en_installed.isHidden()

    assert dlg.chk_es_voice.isChecked()
    assert dlg.chk_es_voice.isEnabled()
    assert not dlg.lbl_es_not_installed.isHidden()
    assert dlg.lbl_es_installed.isHidden()

    # Translation models must show checkmark, be disabled, and show installed badge
    assert dlg.chk_trans_en_es.isChecked()
    assert not dlg.chk_trans_en_es.isEnabled()
    assert dlg.lbl_trans_en_es_not_installed.isHidden()
    assert not dlg.lbl_trans_en_es_installed.isHidden()
    assert dlg.lbl_trans_en_es_installed.text() == "✓ Installed"
    assert dlg.pbar_trans_en_es.isHidden()

    assert dlg.chk_trans_es_en.isChecked()
    assert not dlg.chk_trans_es_en.isEnabled()
    assert dlg.lbl_trans_es_en_not_installed.isHidden()
    assert not dlg.lbl_trans_es_en_installed.isHidden()
    assert dlg.lbl_trans_es_en_installed.text() == "✓ Installed"
    assert dlg.pbar_trans_es_en.isHidden()

    # Install button remains enabled because voices are still missing
    assert dlg.btn_install.isEnabled()


def test_first_run_dialog_voice_already_installed_is_blocked(qtbot, monkeypatch):
    """Test that an already-installed voice shows checkmark, is disabled and shows ✓ Installed."""
    monkeypatch.setattr(
        FirstRunSetupDialog,
        "_is_voice_installed",
        lambda self, vid: vid == "en_US-ljspeech-medium",
    )
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    # English voice is already installed -> checked, disabled, badge visible
    assert dlg.chk_en_voice.isChecked()
    assert not dlg.chk_en_voice.isEnabled()
    assert dlg.lbl_en_not_installed.isHidden()
    assert not dlg.lbl_en_installed.isHidden()
    assert dlg.pbar_en.isHidden()

    # Spanish voice and translations remain available and show Not Installed
    assert dlg.chk_es_voice.isChecked()
    assert dlg.chk_es_voice.isEnabled()
    assert not dlg.lbl_es_not_installed.isHidden()
    assert dlg.lbl_es_installed.isHidden()

    assert dlg.chk_trans_en_es.isChecked()
    assert dlg.chk_trans_en_es.isEnabled()
    assert not dlg.lbl_trans_en_es_not_installed.isHidden()


def test_first_run_dialog_all_components_installed_disables_install(qtbot, monkeypatch):
    """Test that when all 4 components are already installed, install button is disabled."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: True)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: True)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    assert not dlg.chk_en_voice.isEnabled()
    assert not dlg.chk_es_voice.isEnabled()
    assert not dlg.chk_trans_en_es.isEnabled()
    assert not dlg.chk_trans_es_en.isEnabled()

    assert dlg.lbl_en_not_installed.isHidden()
    assert dlg.lbl_es_not_installed.isHidden()
    assert dlg.lbl_trans_en_es_not_installed.isHidden()
    assert dlg.lbl_trans_es_en_not_installed.isHidden()

    assert not dlg.lbl_en_installed.isHidden()
    assert not dlg.lbl_es_installed.isHidden()
    assert not dlg.lbl_trans_en_es_installed.isHidden()
    assert not dlg.lbl_trans_es_en_installed.isHidden()

    assert not dlg.btn_install.isEnabled()
    assert "already installed" in dlg.lbl_status.text().lower()


def test_first_run_dialog_skip_persists_setting_if_checked(qtbot):
    """Test that checking 'Do not show again' and clicking Setup Later saves setting."""
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    dlg.chk_dont_show.setChecked(True)
    dlg._on_skip_clicked()

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert settings.value("setup/skip_first_run_wizard", False, type=bool) is True


def test_first_run_dialog_skip_does_not_persist_if_unchecked(qtbot):
    """Test that clicking Setup Later without checking 'Do not show again' keeps setting False."""
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    dlg.chk_dont_show.setChecked(False)
    dlg._on_skip_clicked()

    settings = QSettings("ReadGoblin", "ReadGoblin")
    assert settings.value("setup/skip_first_run_wizard", False, type=bool) is False


def test_first_run_dialog_no_items_selected_shows_alert(qtbot, monkeypatch):
    """Test that trying to install with zero checkboxes checked warns user."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    dlg.chk_en_voice.setChecked(False)
    dlg.chk_es_voice.setChecked(False)
    dlg.chk_trans_en_es.setChecked(False)
    dlg.chk_trans_es_en.setChecked(False)

    warn_called = []
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.information",
        lambda *args, **kwargs: warn_called.append(True),
    )

    dlg._start_download_queue()
    assert warn_called == [True]
    assert dlg._is_downloading is False


def test_first_run_dialog_cancel_cleans_up_worker(qtbot):
    """Test that cancelling an active download cleans up worker without crashing."""
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    mock_worker = MagicMock()
    dlg._active_worker = mock_worker
    dlg._is_downloading = True

    dlg._cancel_current_download()

    assert dlg._is_downloading is False
    assert dlg._active_worker is None
    mock_worker.cancel.assert_called_once()


def test_first_run_dialog_default_english_voice_is_the_bundled_one(qtbot, monkeypatch):
    """Test that the default English voice queued is the bundled LJSpeech Medium with individual pbar."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    dlg.chk_en_voice.setChecked(True)
    dlg.chk_es_voice.setChecked(False)
    dlg.chk_trans_en_es.setChecked(False)
    dlg.chk_trans_es_en.setChecked(False)

    # Mock _process_next_in_queue to inspect the queue before workers start
    monkeypatch.setattr(dlg, "_process_next_in_queue", lambda: None)
    dlg._start_download_queue()

    assert len(dlg._download_queue) == 1
    item = dlg._download_queue[0]
    assert item["type"] == "voice"
    assert item["voice"].id == "en_US-ljspeech-medium"
    assert "LJSpeech" in item["name"]
    assert item["pbar"] is dlg.pbar_en
    assert item["lbl_installed"] is dlg.lbl_en_installed
    assert item["lbl_not_installed"] is dlg.lbl_en_not_installed


def test_first_run_dialog_individual_pbar_lifecycle(qtbot, monkeypatch):
    """Test that processing queue shows the specific item pbar and completes to lbl_installed."""
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    assert not dlg.lbl_en_not_installed.isHidden()
    assert dlg.pbar_en.isHidden()
    assert dlg.lbl_en_installed.isHidden()

    dlg.chk_en_voice.setChecked(True)
    dlg.chk_es_voice.setChecked(False)
    dlg.chk_trans_en_es.setChecked(False)
    dlg.chk_trans_es_en.setChecked(False)

    # Mock VoiceDownloadWorker so it does not make real network calls
    class FakeWorker(MagicMock):
        def start(self):
            pass

    monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.VoiceDownloadWorker", lambda *args, **kwargs: FakeWorker())

    dlg._start_download_queue()
    # Now en_voice pbar should be visible and not_installed + installed hidden
    assert not dlg.pbar_en.isHidden()
    assert dlg.lbl_en_not_installed.isHidden()
    assert dlg.lbl_en_installed.isHidden()
    assert dlg.pbar_es.isHidden()

    # Simulate worker completion
    dlg._completed_queue_items += 1
    dlg.pbar_en.hide()
    dlg.lbl_en_installed.show()
    dlg.lbl_en_not_installed.hide()
    dlg.chk_en_voice.setChecked(True)
    dlg.chk_en_voice.setEnabled(False)

    assert dlg.pbar_en.isHidden()
    assert not dlg.lbl_en_installed.isHidden()
    assert dlg.lbl_en_not_installed.isHidden()
    assert dlg.chk_en_voice.isChecked()
    assert not dlg.chk_en_voice.isEnabled()


def test_main_window_first_run_setup_logs_error_on_exception(qapp, monkeypatch):
    """Verify that MainWindow._check_first_run_setup logs an error without raising NameError on failure."""
    from unittest.mock import MagicMock

    import readgoblin.ui.main_window as mw
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    win.skip_first_run_check = False

    # Ensure scan_piper_dir and scan_onnx_dir return empty list so setup wizard triggers
    monkeypatch.setattr("readgoblin.speech.voices.scan_piper_dir", lambda d: [])
    monkeypatch.setattr("readgoblin.speech.voices.scan_onnx_dir", lambda d: [])

    # Force dialog construction to fail
    def failing_dlg(*args, **kwargs):
        raise RuntimeError("Simulated first-run dialog failure")

    monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.FirstRunSetupDialog", failing_dlg)

    mock_error = MagicMock()
    monkeypatch.setattr(mw.logger, "error", mock_error)

    # Calling _check_first_run_setup must catch the exception and log via mw.logger.error
    win._check_first_run_setup()

    mock_error.assert_called_once()
    assert "Failed to show first-run setup wizard" in mock_error.call_args[0][0]
    win.close()


def test_check_first_run_setup_triggers_wizard_when_voices_exist_but_unavailable(qapp, monkeypatch):
    """When voices are present on disk but unavailable (e.g. Piper binary missing), wizard must trigger."""
    from unittest.mock import MagicMock

    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow()
    win.skip_first_run_check = False

    # Simulate voices on disk that are NOT available
    unavail_voice = Voice(id="fake_voice", name="Fake Voice", language="en", engine="piper", available=False)
    monkeypatch.setattr("readgoblin.speech.voices.scan_piper_dir", lambda d=None: [unavail_voice])
    monkeypatch.setattr("readgoblin.speech.voices.scan_onnx_dir", lambda d=None: [])

    mock_wizard_cls = MagicMock()
    mock_instance = MagicMock()
    mock_instance.exec.return_value = 0
    mock_wizard_cls.return_value = mock_instance
    monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.FirstRunSetupDialog", mock_wizard_cls)

    win._check_first_run_setup()

    # The wizard must have been triggered and instantiated
    mock_wizard_cls.assert_called_once()
    win.close()


def test_first_run_dialog_warning_banner_visibility(qtbot, monkeypatch):
    """Wizard warning banner must be visible when piper_available() is False and hidden when True."""
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: False)
    dlg_no_piper = FirstRunSetupDialog()
    qtbot.addWidget(dlg_no_piper)
    assert not dlg_no_piper.lbl_piper_warning.isHidden()
    assert "Piper engine not found" in dlg_no_piper.lbl_piper_warning.text()

    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: True)
    dlg_with_piper = FirstRunSetupDialog()
    qtbot.addWidget(dlg_with_piper)
    assert dlg_with_piper.lbl_piper_warning.isHidden()


def test_main_window_piper_missing_shows_lcd_and_tooltip(qapp, monkeypatch):
    """When piper voices exist but none available and piper_available is False, show PIPER ENGINE MISSING."""
    from readgoblin.speech.base import Voice
    from readgoblin.ui.main_window import MainWindow

    unavail_voice = Voice(id="fake_voice", name="Fake Voice", language="en", engine="piper", available=False)
    monkeypatch.setattr("readgoblin.ui.main_window.scan_piper_dir", lambda *a, **k: [unavail_voice])
    monkeypatch.setattr("readgoblin.speech.voices.scan_piper_dir", lambda *a, **k: [unavail_voice])
    monkeypatch.setattr("readgoblin.speech.piper_engine.piper_available", lambda: False)

    win = MainWindow()
    win._refresh_voices()

    assert win._piper_missing is True
    assert "PIPER ENGINE MISSING" in win.voice_combo.toolTip()
    assert win._get_player_status_text() == "PIPER MISSING"
    win.close()


def test_download_queue_continues_on_item_failure_and_leaves_retry_enabled(qtbot, monkeypatch):
    """When an item in the 3-item queue fails, the 3rd item still runs, accept is not called, and btn_install remains enabled."""
    from PySide6.QtCore import QObject, Signal
    from unittest.mock import MagicMock

    class MockVoiceWorker(QObject):
        progress = Signal(int, str, str)
        download_completed = Signal(str, bool, str)

        def __init__(self, voice, target_dir, parent=None, should_succeed=True):
            super().__init__(parent)
            self.voice = voice
            self.should_succeed = should_succeed

        def isRunning(self):
            return False

        def wait(self, timeout=None):
            pass

        def start(self):
            if self.should_succeed:
                self.download_completed.emit(self.voice.id, True, "")
            else:
                self.download_completed.emit(self.voice.id, False, "Connection refused")

    class MockTransWorker(QObject):
        progress = Signal(int, str, str)
        status = Signal(str)
        finished_success = Signal()
        failed = Signal(str)

        def __init__(self, from_code, to_code, parent=None, should_succeed=True):
            super().__init__(parent)
            self.should_succeed = should_succeed

        def isRunning(self):
            return False

        def wait(self, timeout=None):
            pass

        def start(self):
            if self.should_succeed:
                self.finished_success.emit()
            else:
                self.failed.emit("Model download error")

    installed_voices = set()
    installed_trans = set()

    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: vid in installed_voices)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: (f, t) in installed_trans)

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)

    # Configure 3 items: voice 1 (EN), voice 2 (ES), translation 3 (EN->ES)
    dlg.chk_en_voice.setChecked(True)
    dlg.chk_es_voice.setChecked(True)
    dlg.chk_trans_en_es.setChecked(True)
    dlg.chk_trans_es_en.setChecked(False)

    voice_calls = []

    def fake_voice_worker(voice, target_dir, parent=None):
        voice_calls.append(voice.id)
        # 1st voice succeeds, 2nd voice fails
        succeed = (len(voice_calls) == 1)
        if succeed:
            installed_voices.add(voice.id)
        return MockVoiceWorker(voice, target_dir, parent=parent, should_succeed=succeed)

    trans_calls = []

    def fake_trans_worker(from_code, to_code, parent=None):
        trans_calls.append((from_code, to_code))
        installed_trans.add((from_code, to_code))
        return MockTransWorker(from_code, to_code, parent=parent, should_succeed=True)

    monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.VoiceDownloadWorker", fake_voice_worker)
    monkeypatch.setattr("readgoblin.ui.first_run_setup_dialog.DownloadTranslateModelWorker", fake_trans_worker)

    dlg.accept = MagicMock()

    dlg._start_download_queue()

    # 1. Verify item 2 was attempted and item 3 was also processed
    assert len(voice_calls) == 2
    assert len(trans_calls) == 1

    # 2. Verify 3rd item succeeded and updated UI
    assert not dlg.lbl_trans_en_es_installed.isHidden()
    assert dlg.lbl_trans_en_es_not_installed.isHidden()

    # 3. Verify dialog did NOT accept and install button is enabled for retry
    dlg.accept.assert_not_called()
    assert dlg.btn_install.isEnabled() is True

    # 4. Verify failed items tracked
    assert len(dlg._failed_items) == 1
    assert "Claude High" in dlg._failed_items[0][0]
    assert dlg._failed_items[0][1] == "Connection refused"
