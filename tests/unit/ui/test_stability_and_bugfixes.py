from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from PySide6.QtCore import QObject, QThread
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QSlider, QWidget

from readgoblin.speech.voice_catalog import CatalogVoice
from readgoblin.ui.controllers.playback_controller import PlaybackController
from readgoblin.ui.controllers.translation_controller import TranslationController
from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

# Ensure single QApplication exists
app = QApplication.instance() or QApplication([])


class DummyWorker(QThread):
    def __init__(self, voice=None):
        super().__init__()
        self.voice = voice
        self.is_cancelled = False

    def cancel(self):
        self.is_cancelled = True

    def isRunning(self):
        return True


class TestStabilityAndBugfixes(unittest.TestCase):
    def test_qsettings_not_called_on_slider_ticks_but_on_release(self):
        """Regression test for BUG-038: QSettings must not be written on every slider tick."""
        win = QWidget()
        win.coord = MagicMock()
        win.coord.speed = 1.0
        win.slider = QSlider(win)
        win.slider.setValue(15)
        win.vol_slider = QSlider(win)
        win.vol_slider.setValue(75)
        win.lbl_volume = QLabel(win)
        win._refresh = MagicMock()

        ctl = PlaybackController(win)
        ctl.worker = None

        with patch("readgoblin.ui.controllers.playback_controller.QSettings.setValue") as mock_set:
            # Ticking the sliders should NOT persist to QSettings
            ctl.on_speed(15)
            ctl.on_volume(75)
            mock_set.assert_not_called()

            # Releasing the volume slider MUST persist
            ctl.on_volume_slider_released()
            mock_set.assert_any_call("preferences/volume", 75)

            # Releasing speed / live speed MUST persist
            ctl.apply_live_speed()
            mock_set.assert_any_call("preferences/speed", 10)

        win.deleteLater()

    def test_voice_manager_is_voice_in_use_live_attributes(self):
        """Verify _is_voice_in_use queries real runtime attributes: voice_combo, playback worker, and export worker."""
        parent_widget = QWidget()
        voice_combo = QComboBox(parent_widget)
        parent_widget.voice_combo = voice_combo

        # Mock voice object
        active_voice = CatalogVoice(
            id="en_US-lessac-medium",
            name="Lessac",
            language="en",
            language_name="English",
            accent="US",
            gender="Female",
            provider="piper",
            license="MIT",
            quality="medium",
            size_mb=40.0,
            onnx_url="http://mock.onnx",
            json_url="http://mock.json",
            sample_text="Hello",
            github_url="http://mock.git",
        )
        voice_combo.addItem("Lessac", active_voice)

        parent_widget.playback_ctl = MagicMock()
        parent_widget.playback_ctl.worker = None
        parent_widget.export_ctl = MagicMock()
        parent_widget.export_ctl.worker = None

        dlg = VoiceManagerDialog(parent=parent_widget)

        # 1. Voice in combo box is detected as active
        in_use, reason = dlg._is_voice_in_use("en_US-lessac-medium")
        self.assertTrue(in_use)
        self.assertIn("active reading voice", reason)

        # Other voice is not in use
        in_use_other, _ = dlg._is_voice_in_use("other_voice_id")
        self.assertFalse(in_use_other)

        # 2. Voice playing in speech worker is detected
        voice_combo.clear()
        playing_worker = DummyWorker(voice=active_voice)
        parent_widget.playback_ctl.worker = playing_worker

        in_use, reason = dlg._is_voice_in_use("en_US-lessac-medium")
        self.assertTrue(in_use)
        self.assertIn("played by the audio reader", reason)

        # 3. Voice in export worker is detected
        parent_widget.playback_ctl.worker = None
        exporting_worker = DummyWorker(voice=active_voice)
        parent_widget.export_ctl.worker = exporting_worker

        in_use, reason = dlg._is_voice_in_use("en_US-lessac-medium")
        self.assertTrue(in_use)
        self.assertIn("Audio export", reason)

        dlg.deleteLater()
        parent_widget.deleteLater()

    def test_translation_dl_worker_cleanup_on_stop_and_close(self):
        """Verify TranslationController.stop_dl_worker safely cancels and detaches download workers."""
        win = QWidget()
        win._stop_task_lcd = MagicMock()
        win._reset_action_buttons = MagicMock()
        win._refresh = MagicMock()
        win.chk_translate = MagicMock()
        win.coord = MagicMock()

        ctl = TranslationController(win)

        mock_dl_worker = MagicMock()
        mock_dl_worker.wait.return_value = True
        ctl.dl_worker = mock_dl_worker

        ctl.stop_dl_worker(timeout_ms=500)

        # Worker cancel called, references cleared
        mock_dl_worker.cancel.assert_called_once()
        self.assertIsNone(ctl.dl_worker)

        # Test cancel_translate also invokes stop_dl_worker
        ctl.dl_worker = mock_dl_worker
        ctl.cancel_translate()
        self.assertIsNone(ctl.dl_worker)

        win.deleteLater()


if __name__ == "__main__":
    unittest.main()
