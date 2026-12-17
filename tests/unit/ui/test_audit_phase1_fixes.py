"""
Tests verifying Phase 1 fixes from the technical audit:
- DocumentController late signal cancellation without NameError (is_test_env)
- Pyttsx3Engine neutral volume synthesis (100% gain, unscaled normalized bytes)
- PlaybackController jump_sentence raw sentence splitting and language selection
- PlaybackController on_stop stops controller's _speed_timer
- SherpaEngine single unified set_volume definition
- ExportAudioWorker __doc__ placement
- VoiceDownloadWorker tmp_json/tmp_onnx scope before mkdir
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine
from readgoblin.speech.sherpa_engine import SherpaEngine
from readgoblin.speech.base import Voice
from readgoblin.ui.controllers.document_controller import DocumentController
from readgoblin.ui.controllers.playback_controller import PlaybackController
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.voice_manager_dialog import VoiceDownloadWorker
from readgoblin.ui.workers import ExportAudioWorker


@pytest.fixture
def app(qtbot):
    """Ensure QApplication instance is active."""
    app_inst = QApplication.instance() or QApplication([])
    return app_inst


class TestAuditPhase1Fixes:
    def test_document_controller_late_signals_do_not_raise_nameerror(self, qtbot):
        """Verify late signals from retired/cancelled workers return cleanly without NameError."""
        win = MainWindow(skip_first_run_check=True)
        qtbot.addWidget(win)

        doc_ctl = win.document_ctl
        doc_ctl.load_worker = None  # Simulates cancelled worker

        # Invoke callbacks with a mismatched dummy worker
        dummy_worker = MagicMock()

        win._force_async_load = True
        win.sync_load = False

        # In DocumentController.open_path, on_finished, on_failed, on_cancelled are internal callbacks.
        # We test the exact behavior by simulating an asynchronous open_path cancellation race.
        with patch("readgoblin.ui.controllers.document_controller.ExtractWorker.start"):
            win.open_path("test.txt", sync=False)
            current_worker = doc_ctl.load_worker
            assert current_worker is not None

            # User cancels
            doc_ctl.cancel_load()
            assert doc_ctl.load_worker is None

            # Now emit late signals from the retired worker; should not raise NameError
            try:
                current_worker.finished_text.emit(MagicMock())
                current_worker.failed.emit("Late error")
                current_worker.cancelled.emit()
            except NameError as e:
                pytest.fail(f"Late worker signal raised NameError: {e}")

    def test_pyttsx3_engine_synthesize_wav_is_neutral(self, monkeypatch):
        """Verify pyttsx3 synthesize_wav produces neutral volume and does not double scale."""
        eng = Pyttsx3Engine()
        eng.set_volume(0.4)

        # Mock win32com SAPI direct path
        mock_sp = MagicMock()
        mock_stream = MagicMock()
        mock_win32com = MagicMock()
        mock_win32com.client.Dispatch.side_effect = lambda prog_id: mock_sp if "SpVoice" in prog_id else mock_stream

        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setitem(sys.modules, "win32com", mock_win32com)
        monkeypatch.setitem(sys.modules, "win32com.client", mock_win32com.client)

        dummy_wav = (
            b"RIFF\x28\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
            b"\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x04\x00\x00\x00\x00\x00\x00\x00"
        )

        with patch("pathlib.Path.read_bytes", return_value=dummy_wav), \
             patch("readgoblin.speech.audio.normalize_speech_audio", return_value=dummy_wav):
            v = Voice(id="sapi_test", name="SAPI Test", language="en", engine="pyttsx3")
            out = eng.synthesize_wav("Hello world", v, speed=1.0)

            # In direct SAPI, v.Volume must be 100 for neutral synthesis
            assert mock_sp.Volume == 100
            # Result must be the normalized bytes directly (unscaled)
            assert out == dummy_wav

    def test_playback_controller_on_stop_stops_speed_timer(self, qtbot):
        """Verify on_stop stops controller's own _speed_timer rather than looking on window."""
        win = MainWindow(skip_first_run_check=True)
        qtbot.addWidget(win)

        playback_ctl = win.playback_ctl
        playback_ctl._speed_timer.start(500)
        assert playback_ctl._speed_timer.isActive()

        playback_ctl.on_stop()
        assert not playback_ctl._speed_timer.isActive()

    def test_sherpa_engine_has_single_set_volume(self):
        """Verify SherpaEngine defines set_volume and updates player volume correctly."""
        eng = SherpaEngine.__new__(SherpaEngine)
        eng._volume = 1.0
        eng._player = MagicMock()

        eng.set_volume(0.7)
        assert eng._volume == 0.7
        eng._player.set_volume.assert_called_once_with(0.7)

    def test_export_audio_worker_docstring_restored(self):
        """Verify ExportAudioWorker.__doc__ is not None and properly placed."""
        assert ExportAudioWorker.__doc__ is not None
        assert "Background worker synthesizing full document audio" in ExportAudioWorker.__doc__

    def test_voice_download_worker_paths_in_scope_on_mkdir_failure(self, tmp_path):
        """Verify VoiceDownloadWorker handles mkdir failure without UnboundLocalError."""
        from readgoblin.speech.voice_catalog import get_default_catalog

        mock_voice = get_default_catalog()[0]

        worker = VoiceDownloadWorker(mock_voice, target_dir=tmp_path / "protected")

        with patch.object(Path, "mkdir", side_effect=PermissionError("Permission denied")):
            # Running worker should emit download_completed with failure, not crash with UnboundLocalError
            failed_signals = []
            worker.download_completed.connect(lambda v_id, ok, msg: failed_signals.append((v_id, ok, msg)))
            worker.run()

            assert len(failed_signals) == 1
            assert failed_signals[0][1] is False
            assert "Permission denied" in failed_signals[0][2]

    def test_jump_sentence_uses_raw_sentences_and_voice_lang(self, qtbot):
        """Verify jump_sentence uses raw split_sentences and active voice language."""
        from readgoblin.app.state import AppState

        win = MainWindow(skip_first_run_check=True)
        qtbot.addWidget(win)

        # Setup mock coordinator with a chunk containing two sentences
        raw_chunk = "Dr. Smith went to Washington. He met the committee at 5 p.m."
        win.preview.set_original_text(raw_chunk)
        win.coord.get_chunks = MagicMock(return_value=[raw_chunk])
        win.coord.extracted = MagicMock()
        win.coord.position = 0
        win.playback_ctl.active_phrase_idx = 0

        # When stopped and not highlighted, first delta=+1 selects phrase 0
        win.playback_ctl.jump_sentence(1)
        assert win.playback_ctl.active_phrase_idx == 0

        # Next delta=+1 with highlight active advances to phrase 1
        win.playback_ctl.jump_sentence(1)
        assert win.playback_ctl.active_phrase_idx == 1

        # Jump backward (-1) returns to phrase 0
        win.playback_ctl.jump_sentence(-1)
        assert win.playback_ctl.active_phrase_idx == 0
