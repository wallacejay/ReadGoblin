import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.app.state import AppState
from readgoblin.speech.base import Voice
from readgoblin.ui.main_window import MainWindow



class FakeEngine:
    def __init__(self):
        self.spoken = []
        self.speed = 1.0

    def set_speed(self, speed):
        self.speed = speed

    def start(self, text, voice, speed):
        self.spoken.append(text)

    def stop(self):
        pass


def test_ui_speed_change_updates_running_worker(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "doc.txt"
    p.write_text("Sentence one.\n\nSentence two.\n\nSentence three.", encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.on_start()
    assert win.coord.state.state == AppState.PLAYING
    assert win.playback_ctl.worker is not None

    # Change speed via slider to 1.5x (value 15)
    win.slider.setValue(15)
    assert win.coord.speed == 1.5
    assert win.playback_ctl.worker.speed == 1.5

    win.on_stop()
    assert win.coord.state.state == AppState.STOPPED


def test_ui_seek_while_playing_repositions_and_continues(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "doc.txt"
    p.write_text("Paragraph one.\n\nParagraph two.\n\nParagraph three.\n\nParagraph four.", encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.on_start()
    assert win.coord.state.state == AppState.PLAYING
    assert win.playback_ctl.worker is not None

    # Simulate moving seek slider to 50% (chunk 2)
    win.seek.setValue(500)
    win._on_seek_released()

    assert win.coord.state.state == AppState.PLAYING
    assert win.coord.position == 2
    assert win.playback_ctl.worker is not None

    win.on_stop()


def test_ui_voice_change_while_playing_relaunches_worker(qapp, tmp_path, monkeypatch):
    win = MainWindow()
    p = tmp_path / "doc.txt"
    p.write_text("Hello there.\n\nAnother one.", encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.on_start()
    assert win.coord.state.state == AppState.PLAYING
    old_worker = win.playback_ctl.worker

    # Simulate switching voice
    v2 = Voice(id="voice2", name="Voice Two", language="en", engine="fake", available=True)
    win.voice_combo.addItem(v2.name, v2)
    win.voice_combo.setCurrentIndex(win.voice_combo.count() - 1)

    assert win.playback_ctl.worker is not None
    assert win.playback_ctl.worker is not old_worker
    assert win.coord.state.state == AppState.PLAYING

    win.on_stop()


def test_ui_translation_failure_retains_original_text(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "readgoblin.translation.argos_translator.ArgosTranslator.is_available",
        lambda self: True,
    )
    win = MainWindow()
    try:
        p = tmp_path / "sample.txt"
        p.write_text("Original English content that must not disappear.", encoding="utf-8")
        win.open_path(str(p))

        class DummyWorker:
            def __init__(self, *args, **kwargs):
                class DummySignal:
                    def connect(self, f):
                        pass
                self.finished_text = DummySignal()
                self.failed = DummySignal()

            def start(self):
                pass

            def cancel(self):
                pass

            def wait(self, ms=1000):
                pass

        monkeypatch.setattr("readgoblin.ui.workers.TranslateWorker", DummyWorker)

        win.chk_translate.setChecked(True)
        assert not win.chk_translate.isEnabled()

        # Simulate translate failure
        win._on_translate_failed("Model file missing or corrupted")

        assert win.chk_translate.isEnabled()
        assert win.preview.original_edit.toPlainText() == "Original English content that must not disappear."
        assert win.preview.currentIndex() == 0
        assert win.coord.state.state == AppState.ERROR
    finally:
        win.close()
        win.deleteLater()



def test_ui_live_voice_and_speed_change_flushes_speed_and_purges_audio(qapp, tmp_path, monkeypatch):
    """Verify that changing speed and voice concurrently flushes the speed debouncer,
    aborts previous audio without error, and launches the new worker with the updated speed."""
    win = MainWindow()
    p = tmp_path / "doc.txt"
    p.write_text("Sentence one.\n\nSentence two.", encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.on_start()
    assert win.coord.state.state == AppState.PLAYING

    # Change speed slider (starts 250ms debounce timer)
    win.slider.setValue(15)  # 1.5x
    assert win.playback_ctl._speed_timer.isActive()

    # Change voice while speed debounce timer is still pending
    v2 = Voice(id="voice2", name="Voice Two", language="en", engine="fake", available=True)
    win.voice_combo.addItem(v2.name, v2)
    win.voice_combo.setCurrentIndex(win.voice_combo.count() - 1)

    # Timer must have been flushed immediately
    assert not win.playback_ctl._speed_timer.isActive()
    # New worker must have picked up the new speed 1.5
    assert win.playback_ctl.worker is not None
    assert win.playback_ctl.worker.speed == 1.5
    assert win.coord.state.state == AppState.PLAYING

    win.on_stop()
    win.close()


def test_speed_badge_is_only_an_indicator(qapp):
    """The 1.0x badge only displays the speed; the speed slider is the only control."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    win = MainWindow()
    assert win.coord.speed == 1.0
    assert win.lbl_speed.text() == "1.0x"

    # Clicking the badge does nothing (no cycling, no pointing-hand cursor).
    for _ in range(3):
        QTest.mouseClick(win.lbl_speed, Qt.LeftButton)
    assert win.coord.speed == 1.0
    assert win.slider.value() == 10
    assert win.lbl_speed.text() == "1.0x"
    assert win.lbl_speed.cursor().shape() != Qt.PointingHandCursor

    # The slider drives the badge.
    win.slider.setValue(15)
    assert win.lbl_speed.text() == "1.5x"

    win.close()


def test_ui_live_speed_change_restarts_worker_with_new_speed(qapp, tmp_path, monkeypatch):
    """Verify that moving speed slider and releasing while playing restarts worker immediately."""
    win = MainWindow()
    p = tmp_path / "doc.txt"
    p.write_text("Sentence one.\n\nSentence two.", encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    win.on_start()
    assert win.coord.state.state == AppState.PLAYING
    w1 = win.playback_ctl.worker
    assert w1 is not None
    assert w1.speed == 1.0

    # User adjusts speed slider to 1.8x and releases it
    win.slider.setValue(18)
    win.playback_ctl.on_speed_slider_released()

    w2 = win.playback_ctl.worker
    assert w2 is not None
    assert w2 is not w1
    assert w2.speed == 1.8
    assert win.coord.state.state == AppState.PLAYING

    win.on_stop()
    win.close()

def test_jump_sentence_debounces_rapid_clicks(qapp, qtbot, tmp_path, monkeypatch):
    """Verify that rapid bursts of NEXT or PREV debounce audio worker launch,
    updating UI immediately but launching exactly one worker for the final phrase."""
    from unittest.mock import MagicMock
    win = MainWindow()
    qtbot.addWidget(win)

    p = tmp_path / "doc.txt"
    text = " ".join([f"Sentence number {i} is here." for i in range(10)])
    p.write_text(text, encoding="utf-8")
    win.open_path(str(p))

    monkeypatch.setattr(win, "_engine_factory_for", lambda voice: lambda: FakeEngine())

    launch_mock = MagicMock()
    monkeypatch.setattr(win, "_launch_worker", launch_mock)

    # Set playing state without starting background thread
    win.coord.state.transition(AppState.PLAYING)
    assert win.coord.state.state == AppState.PLAYING

    # User clicks NEXT 5 times in rapid succession (<180ms between clicks)
    for _ in range(5):
        win.playback_ctl.jump_sentence(1)

    # During the burst, _launch_worker has NOT been called yet
    assert launch_mock.call_count == 0
    # Coordinate / phrase index updated immediately
    assert win.playback_ctl.active_phrase_idx == 5

    # Wait for debounce timer (180ms) to expire
    qtbot.wait(300)

    # Exactly one worker was launched for phrase index 5
    assert launch_mock.call_count == 1
    assert launch_mock.call_args[1]["start_phrase_idx"] == 5

    # Test PREV sentence restart debounce while playing
    launch_mock.reset_mock()
    win.playback_ctl._current_phrase_start_time = 0.0  # simulate >1.2s elapsed
    win.playback_ctl.jump_sentence(-1)
    assert launch_mock.call_count == 0
    qtbot.wait(300)
    assert launch_mock.call_count == 1

    win.on_stop()
    win.close()

