import io
import pathlib
import tempfile
import wave
import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.speech.base import Voice
from readgoblin.speech.piper_engine import PiperEngine
from readgoblin.speech.pyttsx3_engine import Pyttsx3Engine
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.preview import InteractiveTextEdit, DocumentPreviewWidget
from readgoblin.ui.theme import (
    PARAGRAPH_HIGHLIGHT_DARK,
    PARAGRAPH_HIGHLIGHT_LIGHT,
    get_theme_stylesheet,
)
from readgoblin.ui.workers import ExportAudioWorker, SpeakWorker



def _generate_dummy_wav(duration_secs: float = 0.5, rate: int = 22050) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        # 16-bit PCM samples with value 10000
        samples = (10000).to_bytes(2, "little", signed=True) * int(rate * duration_secs)
        w.writeframes(samples)
    return bio.getvalue()


def test_piper_engine_volume_scaling():
    engine = PiperEngine()
    engine.set_volume(0.5)
    assert engine._volume == 0.5

    dummy_wav = _generate_dummy_wav(0.1)
    scaled_wav = engine._scale_volume(dummy_wav)

    # Check scaled sample amplitude
    with wave.open(io.BytesIO(scaled_wav), "rb") as r:
        frames = r.readframes(1)
        sample = int.from_bytes(frames, "little", signed=True)
        # 10000 * 0.5 = 5000
        assert abs(sample - 5000) <= 5


def test_pyttsx3_engine_volume_setting():
    engine = Pyttsx3Engine()
    engine.set_volume(0.7)
    assert engine._volume == 0.7


def test_speak_worker_volume_setting():
    engine = PiperEngine()
    worker = SpeakWorker(lambda: engine, Voice("v1", "Voice 1", "en", "piper", True), ["Chunk 1"], volume=0.8)
    assert worker.volume == 0.8
    worker.set_volume(0.4)
    assert worker.volume == 0.4


def test_interactive_text_edit_chunk_mapping(qapp):
    edit = InteractiveTextEdit()
    chunks = [
        "First paragraph about machine learning.",
        "Second paragraph about neural networks.",
        "Third paragraph concluding the paper.",
    ]
    full_text = "\n\n".join(chunks)
    edit.setPlainText(full_text)
    edit.set_chunks(chunks)

    # Verify offset computation
    assert len(edit._offsets) == 3
    assert edit._offsets[0] == (0, len(chunks[0]))

    # Test chunk determination at position in chunk 1
    pos_in_chunk_1 = len(chunks[0]) + 4  # inside second chunk
    captured_chunks = []
    edit.chunk_double_clicked.connect(captured_chunks.append)

    # Simulate cursor position
    cursor = edit.textCursor()
    cursor.setPosition(pos_in_chunk_1)
    edit.setTextCursor(cursor)

    # Trigger click handler
    for i, (start, end) in enumerate(edit._offsets):
        if start <= pos_in_chunk_1 <= end:
            edit.chunk_double_clicked.emit(i)
            break

    assert captured_chunks == [1]


def test_document_preview_dark_mode_highlight(qapp):
    preview = DocumentPreviewWidget()
    preview.set_original_text("Paragraph one.\n\nParagraph two.")

    # Light mode highlight
    preview.set_dark_mode(False)
    preview.highlight_chunk("Paragraph one.")
    sels = preview.original_edit.extraSelections()
    assert len(sels) == 1
    assert sels[0].format.background().color().name().upper() == PARAGRAPH_HIGHLIGHT_LIGHT.name().upper()

    # Dark mode highlight
    preview.set_dark_mode(True)
    preview.highlight_chunk("Paragraph two.")
    sels_dark = preview.original_edit.extraSelections()
    assert len(sels_dark) == 1
    assert sels_dark[0].format.background().color().name().upper() == PARAGRAPH_HIGHLIGHT_DARK.name().upper()


def test_theme_stylesheet_generation():
    from readgoblin.ui.theme_tokens import DARK, LIGHT

    light_css = get_theme_stylesheet(False)
    assert LIGHT["sheetColor"] in light_css
    assert "QTabWidget" in light_css
    assert "transport_panel" in light_css

    dark_css = get_theme_stylesheet(True)
    assert DARK["sheetColor"] in dark_css
    assert DARK["lcdBg"] in dark_css
    assert "QPushButton#btn_open" in dark_css
    assert "QPushButton#btn_menu" in dark_css
    assert "QPushButton#btn_theme" in dark_css
    assert DARK["openText"] in dark_css
    assert DARK["menuBtnText"] in dark_css


def test_export_audio_worker_generates_valid_wav(tmp_path):
    class MockEngine:
        def __init__(self):
            self.speed = 1.0
            self.volume = 1.0

        def set_speed(self, s):
            self.speed = s

        def set_volume(self, v):
            self.volume = v

        def synthesize_wav(self, text, voice, speed):
            return _generate_dummy_wav(0.2)

        def _scale_volume(self, wav):
            return wav

    out_file = tmp_path / "exported_test.wav"
    chunks = ["Hello world.", "This is a test of export audio."]
    voice = Voice("v1", "Test Voice", "en", "mock", True)

    progress_events = []
    worker = ExportAudioWorker(
        lambda: MockEngine(),
        voice,
        chunks,
        out_file,
        speed=1.2,
        volume=0.9,
    )
    worker.progress.connect(lambda cur, tot: progress_events.append((cur, tot)))

    worker.run()

    assert out_file.exists()
    assert out_file.stat().st_size > 44
    assert len(progress_events) == 2
    assert progress_events[-1] == (2, 2)

    # Verify the exported file is a valid readable WAV
    with wave.open(str(out_file), "rb") as r:
        assert r.getnchannels() == 1
        assert r.getsampwidth() == 2
        assert r.getframerate() == 22050
        assert r.getnframes() > 0


def test_main_window_volume_and_theme_controls(qapp, tmp_path):
    doc_path = tmp_path / "paper.txt"
    doc_path.write_text("Introduction to AI.\n\nDeep learning models.\n\nConclusions.")

    w = MainWindow()
    w.open_path(str(doc_path))

    # Test initial volume
    assert w.volume == 1.0
    assert w.vol_slider.value() == 100

    # Test slider change
    w.vol_slider.setValue(60)
    assert abs(w.volume - 0.6) < 0.01
    assert w.lbl_volume.text() == "60%"

    # Test volume adjustment
    w._adjust_volume(-20)
    assert w.vol_slider.value() == 40
    assert abs(w.volume - 0.4) < 0.01

    # Test dark mode toggle (starts in dark mode by default)
    assert w.is_dark_theme is True
    assert "Light Mode" in w.btn_theme.text()
    w.toggle_theme()
    assert w.is_dark_theme is False
    assert "Dark Mode" in w.btn_theme.text()
    w.toggle_theme()
    assert w.is_dark_theme is True

    # Test click-to-speak seeking
    w.seek_to_chunk(1)
    assert w.coord.position == 1
    w.seek_to_chunk(2)
    assert w.coord.position == 2


def test_export_worker_cancellation(tmp_path):
    class SlowMockEngine:
        def __init__(self):
            self.stop_called = False

        def synthesize_wav(self, text, voice, speed):
            return _generate_dummy_wav(0.1)

        def stop(self):
            self.stop_called = True

    out_file = tmp_path / "cancelled_export.wav"
    worker = ExportAudioWorker(
        SlowMockEngine,
        Voice("v1", "Voice 1", "en", "piper", True),
        ["Chunk 1", "Chunk 2", "Chunk 3"],
        str(out_file),
    )
    failed_messages = []
    worker.failed.connect(lambda err: failed_messages.append(err))

    # Request stop before running or mid-flight
    worker.request_stop()
    assert worker._stop is True
    assert worker._is_cancelled is True

    worker.run()
    # Output file must be cleaned up / unlinked and no failure should be emitted
    assert not out_file.exists()
    assert failed_messages == []


def test_main_window_export_cancel_button(qapp, tmp_path):
    doc_path = tmp_path / "cancel_test.txt"
    doc_path.write_text("Test document content.")

    w = MainWindow()
    w.open_path(str(doc_path))

    # Cancel button exists and is initially hidden
    assert hasattr(w, "btn_cancel_task")
    assert w.btn_cancel_task.isHidden()

    # Triggering cancel when no worker is running does not error
    w._on_cancel_task_clicked()
    assert w.btn_cancel_task.isHidden()



def test_export_audio_worker_uses_part_file_and_atomic_replace(tmp_path):
    """Verify that export writes to .part and preserves pre-existing target on cancel."""
    class DummyWavEngine:
        def synthesize_wav(self, text, voice, speed):
            return _generate_dummy_wav(0.1)

    out_file = tmp_path / "song.wav"
    out_file.write_text("pre-existing content", encoding="utf-8")
    part_file = out_file.with_suffix(out_file.suffix + ".part")

    # 1. Cancellation preserves original file
    worker = ExportAudioWorker(
        DummyWavEngine,
        Voice("v1", "Voice 1", "en", "piper", True),
        ["Chunk 1", "Chunk 2"],
        str(out_file),
    )
    worker.request_stop()
    worker.run()

    assert out_file.exists()
    assert out_file.read_text(encoding="utf-8") == "pre-existing content"
    assert not part_file.exists()

    # 2. Successful export replaces destination atomically
    worker2 = ExportAudioWorker(
        DummyWavEngine,
        Voice("v1", "Voice 1", "en", "piper", True),
        ["Chunk 1", "Chunk 2"],
        str(out_file),
    )
    finished_files = []
    worker2.export_finished.connect(lambda f: finished_files.append(f))
    worker2.run()

    assert not part_file.exists()
    assert out_file.exists()
    assert finished_files == [str(out_file)]
    assert out_file.read_bytes()[:4] == b"RIFF"


def test_export_audio_worker_isolated_from_live_speed_changes(qapp, monkeypatch):
    """Verify that PlaybackController produces isolated engine/manager for export."""
    from PySide6.QtCore import QObject
    from readgoblin.speech.base import Voice
    from readgoblin.ui.controllers.playback_controller import PlaybackController

    dummy_win = QObject()
    ctl = PlaybackController(dummy_win)
    piper_voice = Voice("p1", "Piper Test", "en", "piper", True)

    live_factory = ctl.engine_factory_for(piper_voice, for_export=False)
    export_factory = ctl.engine_factory_for(piper_voice, for_export=True)

    live_engine = live_factory()
    export_engine = export_factory()

    # Process managers must be different instances
    assert live_engine._process_manager is not None
    assert export_engine._process_manager is not None
    assert live_engine._process_manager is not export_engine._process_manager

    # Cancelling live manager does not cancel export manager
    live_engine._process_manager.cancel_current()
    assert live_engine._process_manager._stop_event.is_set()
    assert not export_engine._process_manager._stop_event.is_set()

    export_engine._process_manager.shutdown()


def test_export_worker_force_shutdown_on_app_close(tmp_path):
    """Verify that force_shutdown_engine safely terminates dedicated process manager."""
    from unittest.mock import MagicMock

    mock_mgr = MagicMock()
    mock_engine = MagicMock()
    mock_engine._process_manager = mock_mgr

    worker = ExportAudioWorker(
        lambda: mock_engine,
        Voice("v1", "Voice 1", "en", "piper", True),
        ["Chunk 1"],
        str(tmp_path / "out.wav"),
    )
    worker.engine = mock_engine

    worker.force_shutdown_engine()
    assert worker._stop is True
    assert worker._is_cancelled is True
    mock_mgr.shutdown.assert_called_once()
