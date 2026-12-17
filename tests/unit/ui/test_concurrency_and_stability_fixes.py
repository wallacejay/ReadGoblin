"""
Unit tests for concurrency, worker lifecycle, disk full detection, and voice safety fixes.
"""

from __future__ import annotations

import errno
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication, QWidget

# Ensure QApplication exists for Qt widget tests
app = QApplication.instance()
if app is None:
    app = QApplication([])

from readgoblin.speech.voice_catalog import CatalogVoice, uninstall_voice
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.translation_manager_dialog import (
    _RETIRED_DOWNLOAD_WORKERS,
    _safe_cleanup_retired_worker,
)
from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog
from readgoblin.ui.workers import ExportAudioWorker


class SlowCancelWorker(QThread):
    def __init__(self):
        super().__init__()
        self.stop_requested = False

    def cancel(self):
        self.stop_requested = True

    def run(self):
        # Stays alive for a short time after cancel, simulating network download teardown
        start = time.time()
        while time.time() - start < 0.5:
            time.sleep(0.02)


class TestConcurrencyAndStabilityFixes(unittest.TestCase):
    def test_translation_download_manager_retires_worker_cleanly(self):
        """Verify that shutting the download manager down (app close) while its worker still runs retires it."""
        from readgoblin.ui.translation_download import TranslationDownloadManager

        manager = TranslationDownloadManager()
        worker = SlowCancelWorker()
        worker.start()
        manager._worker = worker
        manager._key = ("en", "es")

        # Trigger safe termination (what happens when the application closes)
        manager.shutdown(timeout_ms=200)
        self.assertTrue(worker.stop_requested)

        # Because worker takes 500ms to exit, wait(200) expires and it gets added to _RETIRED_DOWNLOAD_WORKERS
        self.assertIn(worker, _RETIRED_DOWNLOAD_WORKERS)

        # Once worker finishes, safe cleanup removes it
        worker.wait(1000)
        _safe_cleanup_retired_worker(worker)
        self.assertNotIn(worker, _RETIRED_DOWNLOAD_WORKERS)
        self.assertFalse(manager.is_active())

    def test_export_audio_worker_disk_full_detection(self):
        """Verify that ExportAudioWorker detects disk full errors and emits DISK_FULL signal."""
        enospc_err = OSError(errno.ENOSPC, "No space left on device")
        self.assertTrue(ExportAudioWorker._is_disk_full_error(enospc_err))

        win_disk_full = OSError()
        win_disk_full.winerror = 112
        self.assertTrue(ExportAudioWorker._is_disk_full_error(win_disk_full))

        normal_err = ValueError("Invalid audio parameter")
        self.assertFalse(ExportAudioWorker._is_disk_full_error(normal_err))

    def test_voice_manager_prevents_uninstall_of_active_voice(self):
        """Verify that VoiceManagerDialog disables uninstall and blocks removal if voice is in use."""
        parent_widget = QWidget()
        parent_widget.coord = MagicMock()
        parent_widget.coord.config.voice = "es_ES-davefx-medium"
        parent_widget.export_worker = None
        parent_widget.audio = MagicMock()
        parent_widget.audio.is_playing.return_value = False

        dlg = VoiceManagerDialog(parent=parent_widget)

        in_use, reason = dlg._is_voice_in_use("es_ES-davefx-medium")
        self.assertTrue(in_use)
        self.assertIn("active", reason.lower())

        not_in_use, _ = dlg._is_voice_in_use("other_voice_id")
        self.assertFalse(not_in_use)

        # Test _confirm_uninstall_voice warns and aborts when voice is in use
        active_voice = CatalogVoice(
            id="es_ES-davefx-medium",
            name="Davefx",
            language="es",
            language_name="Spanish",
            accent="Spain",
            gender="Male",
            provider="piper",
            license="MIT",
            quality="medium",
            size_mb=40.0,
            onnx_url="http://mock.onnx",
            json_url="http://mock.json",
            sample_text="Hola",
            github_url="http://mock.git",
        )
        with patch("readgoblin.ui.voice_manager_dialog.QMessageBox.warning") as mock_warn:
            dlg._confirm_uninstall_voice(active_voice)
            mock_warn.assert_called_once()
        dlg.deleteLater()
        parent_widget.deleteLater()

    def test_voice_catalog_safe_uninstall_when_onnx_locked(self):
        """Verify uninstall_voice does not delete json if onnx is locked with PermissionError."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            v_dir = Path(tmp_dir)
            onnx_file = v_dir / "test_voice.onnx"
            json_file = v_dir / "test_voice.onnx.json"
            onnx_file.write_text("dummy onnx content")
            json_file.write_text("{}")

            # Mock unlink on the onnx file to raise PermissionError
            orig_unlink = Path.unlink
            def mock_unlink(path_self, *args, **kwargs):
                if path_self.name == "test_voice.onnx":
                    raise PermissionError("Locked by process")
                return orig_unlink(path_self, *args, **kwargs)

            with patch.object(Path, "unlink", side_effect=mock_unlink):
                deleted = uninstall_voice("test_voice", voices_dir=v_dir)

            # Neither file should have been deleted (atomic abort)
            self.assertTrue(onnx_file.is_file())
            self.assertTrue(json_file.is_file())

    def test_concurrency_checks_in_main_window(self):
        """Verify on_export_audio and on_translate_toggle abort if the other worker is active."""
        win = MainWindow()
        win.translation_ctl.worker = MagicMock()
        with patch("readgoblin.ui.main_window.QMessageBox.information") as mock_info:
            win.export_ctl.on_export_audio()
            mock_info.assert_called_once()
            self.assertIn("translation", mock_info.call_args[0][2].lower())

        win.translation_ctl.worker = None
        win.export_ctl.worker = MagicMock()
        with patch("readgoblin.ui.main_window.QMessageBox.information") as mock_info:
            win.on_translate_toggle(True)
            mock_info.assert_called_once()
            self.assertIn("export", mock_info.call_args[0][2].lower())

        win.export_ctl.worker = None
        win.close()
        win.deleteLater()


if __name__ == "__main__":
    unittest.main()
