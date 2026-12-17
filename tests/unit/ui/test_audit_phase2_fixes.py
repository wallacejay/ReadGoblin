"""
Tests verifying Phase 2 fixes from the technical audit:
- AudioPlayer POSIX pause budget compensation & UnboundLocalError protection
- AudioPlayer Windows SND_PURGE release on temporary unlinking
- ExportAudioWorker fail-safety (no silent exception swallowing)
- VoiceManagerDialog voice_uninstalled signal and PlaybackController clear_cached_engine
- DocumentPreviewWidget _scroll_anim deleteLater cleanup
- PiperEngine _ensure_piper_config_compatible memoization
"""

import pathlib
import sys
import time
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.speech.audio_player import AudioPlayer
from readgoblin.speech.piper_engine import _CHECKED_PIPER_CONFIGS, _ensure_piper_config_compatible
from readgoblin.speech.sanitize import _LOANWORDS_AND_NAMES_ES
from readgoblin.ui.controllers.playback_controller import PlaybackController
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import DocumentPreviewWidget
from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog
from readgoblin.ui.workers import ExportAudioWorker, SpeakWorker


@pytest.fixture
def app(qtbot):
    """Ensure QApplication instance is active."""
    app_inst = QApplication.instance() or QApplication([])
    return app_inst


class TestAuditPhase2Fixes:
    def test_audio_player_posix_popen_failure_no_unboundlocalerror(self, monkeypatch):
        """Verify AudioPlayer._play_posix_subprocess handles Popen failure without UnboundLocalError."""
        player = AudioPlayer()
        monkeypatch.setattr(sys, "platform", "linux")

        with patch("subprocess.Popen", side_effect=FileNotFoundError("Executable not found")):
            try:
                player._play_posix_subprocess(["paplay"], b"RIFFdummy", dur=1.0, stop_event=None)
            except UnboundLocalError as e:
                pytest.fail(f"_play_posix_subprocess raised UnboundLocalError: {e}")
            except FileNotFoundError:
                pass  # Original error allowed to propagate

    def test_audio_player_windows_snd_purge_called_on_cleanup(self, monkeypatch, tmp_path):
        """Verify AudioPlayer._play_windows calls PlaySound with SND_PURGE to release file lock."""
        player = AudioPlayer()
        monkeypatch.setattr(sys, "platform", "win32")

        mock_winsound = MagicMock()
        mock_winsound.SND_ASYNC = 1
        mock_winsound.SND_FILENAME = 2
        mock_winsound.SND_PURGE = 4
        monkeypatch.setitem(sys.modules, "winsound", mock_winsound)

        dummy_wav = (
            b"RIFF\x28\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
            b"\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x04\x00\x00\x00\x00\x00\x00\x00"
        )
        player._play_windows(dummy_wav, dur=0.01, stop_event=None)

        # Must call SND_PURGE to release file descriptor before unlinking
        mock_winsound.PlaySound.assert_any_call(None, mock_winsound.SND_PURGE)

    def test_export_audio_worker_does_not_silently_swallow_encoding_exceptions(self, tmp_path):
        """Verify ExportAudioWorker emits failed signal when chunk encoding raises an exception."""
        output_file = tmp_path / "test_export.mp3"
        mock_engine = MagicMock()
        mock_engine.synthesize_wav.return_value = (
            b"RIFF\x28\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
            b"\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x04\x00\x00\x00\x00\x00\x00\x00"
        )
        mock_voice = MagicMock()

        worker = ExportAudioWorker(
            engine_factory=lambda: mock_engine,
            voice=mock_voice,
            chunks=["This chunk should fail encoding."],
            output_path=output_file,
            speed=1.0,
            volume=1.0,
        )

        # Simulate lameenc or wave writing failure
        with patch("lameenc.Encoder", side_effect=RuntimeError("Encoder internal crash")):
            failed_signals = []
            worker.failed.connect(lambda msg: failed_signals.append(msg))
            worker.run()

            assert len(failed_signals) == 1
            assert "Encoder internal crash" in failed_signals[0] or "Error encoding chunk" in failed_signals[0]

    def test_playback_controller_clear_cached_engine(self, qtbot):
        """Verify clear_cached_engine stops and clears cached Sherpa engine."""
        win = MainWindow(skip_first_run_check=True)
        qtbot.addWidget(win)
        ctl = win.playback_ctl

        mock_eng = MagicMock()
        mock_eng._model_path = "/path/to/voices/test_voice.onnx"
        ctl._cached_sherpa_engine = mock_eng

        # Invalidate specific matching voice
        ctl.clear_cached_engine("test_voice")
        assert ctl._cached_sherpa_engine is None
        mock_eng.stop.assert_called_once()

    def test_voice_manager_dialog_emits_voice_uninstalled(self, qtbot, tmp_path):
        """Verify VoiceManagerDialog has and emits voice_uninstalled signal."""
        dlg = VoiceManagerDialog(voices_dir=tmp_path)
        qtbot.addWidget(dlg)

        uninstalled_voices = []
        dlg.voice_uninstalled.connect(lambda vid: uninstalled_voices.append(vid))

        mock_voice = MagicMock()
        mock_voice.id = "es_ES-test-medium"
        mock_voice.name = "Test Voice"
        mock_voice.size_mb = 50.0

        with patch("readgoblin.ui.voice_manager_dialog.QMessageBox.question", return_value=16384), \
             patch("readgoblin.ui.voice_manager_dialog.uninstall_voice", return_value=True), \
             patch.object(dlg, "_is_voice_in_use", return_value=(False, "")):
            dlg._confirm_uninstall_voice(mock_voice)

        assert len(uninstalled_voices) == 1
        assert uninstalled_voices[0] == "es_ES-test-medium"

    def test_document_preview_scroll_anim_deletelater(self, qtbot):
        """Verify DocumentPreviewWidget._scroll_to_paragraph calls deleteLater on existing animation."""
        preview = DocumentPreviewWidget()
        qtbot.addWidget(preview)
        preview.show()
        preview.resize(400, 300)

        mock_anim = MagicMock()
        preview._scroll_anim = mock_anim

        preview.set_original_text("Paragraph\n\n" * 100)
        QApplication.processEvents()

        preview._scroll_to_paragraph(preview.original_edit, target_pos=500)

        mock_anim.stop.assert_called()
        mock_anim.deleteLater.assert_called_once()

    def test_piper_engine_config_compatibility_memoization(self, tmp_path):
        """Verify _ensure_piper_config_compatible memoizes checked paths to avoid repeated disk I/O."""
        dummy_model = tmp_path / "memo_test.onnx"
        dummy_json = tmp_path / "memo_test.onnx.json"
        dummy_json.write_text('{"piper_version": "1.0.0"}', encoding="utf-8")

        _CHECKED_PIPER_CONFIGS.clear()

        with patch("builtins.open", wraps=open) as mock_open:
            # First call reads file
            _ensure_piper_config_compatible(dummy_model)
            assert str(dummy_model) in _CHECKED_PIPER_CONFIGS
            first_count = mock_open.call_count

            # Second call must hit memoization cache and NOT open file
            _ensure_piper_config_compatible(dummy_model)
            assert mock_open.call_count == first_count

    def test_sanitize_loanwords_has_unique_cooper(self):
        """Verify _LOANWORDS_AND_NAMES_ES correctly handles Cooper loanword without dictionary syntax errors."""
        assert "Cooper" in _LOANWORDS_AND_NAMES_ES
        assert _LOANWORDS_AND_NAMES_ES["Cooper"] == "Cúper"
        assert "Cooper-pair box" in _LOANWORDS_AND_NAMES_ES
