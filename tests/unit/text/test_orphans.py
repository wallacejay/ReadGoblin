import pytest

pytest.importorskip("PySide6.QtWidgets")

from readgoblin.speech.base import Voice
from readgoblin.ui.main_window import MainWindow


class SlowFake:
    def set_speed(self, s):
        pass

    def start(self, text, voice, speed):
        import time

        time.sleep(0.2)

    def stop(self):
        pass


def _window(qapp):
    w = MainWindow()
    w._engine_factory_for = lambda voice: SlowFake
    w.open_path("tests/fixtures/sample.txt")
    return w


def test_stale_chunk_done_ignored(qapp):
    w = _window(qapp)
    w.on_start()
    old = w.playback_ctl.worker
    assert old is not None
    w.playback_ctl.stop_worker()
    pos = w.coord.position
    old.chunk_done.emit(0)
    qapp.processEvents()
    assert w.coord.position == pos
    assert w.coord.state.state.value != "finished"


def test_stale_finished_does_not_kill_new_session(qapp):
    w = _window(qapp)
    w.on_start()
    old = w.playback_ctl.worker
    w.playback_ctl.stop_worker()
    va = Voice(id="a", name="A", language="en", engine="fake", available=True)
    w.playback_ctl.launch_worker(va)
    new = w.playback_ctl.worker
    assert new is not None and new is not old
    old.finished_all.emit()
    qapp.processEvents()
    assert w.playback_ctl.worker is new
    assert w.coord.state.state.value == "playing"
    w.playback_ctl.stop_worker()


def test_voice_switch_keeps_position_moving(qapp):
    import time

    w = _window(qapp)
    w.on_start()
    time.sleep(0.3)
    va = Voice(id="a", name="A", language="en", engine="fake", available=True)
    vb = Voice(id="b", name="B", language="en", engine="fake", available=True)
    w.voice_combo.addItem("A", va)
    w.voice_combo.addItem("B", vb)
    w.voice_combo.setCurrentIndex(w.voice_combo.findData(va))
    qapp.processEvents()
    first = w.playback_ctl.worker
    w.voice_combo.setCurrentIndex(w.voice_combo.findData(vb))
    qapp.processEvents()
    assert w.playback_ctl.worker is not None and w.playback_ctl.worker is not first
    assert w.coord.state.state.value == "playing"
    w.playback_ctl.stop_worker()


def test_seek_while_playing_relaunches(qapp):
    w = _window(qapp)
    w.on_start()
    total = len(w.coord.get_chunks())
    assert total > 1
    w.seek.setValue(1000)
    w._on_seek_released()
    qapp.processEvents()
    assert w.coord.position == total - 1
    assert w.playback_ctl.worker is not None
    assert w.coord.state.state.value == "playing"
    w.playback_ctl.stop_worker()
