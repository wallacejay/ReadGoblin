"""
Unit tests for the centralized WorkerLifecycleManager.

Verifies:
1. Polymorphic cooperative cancellation across different worker APIs (cancel, request_stop, stop).
2. Retention of running QThread workers to prevent premature Python GC destruction.
3. Automatic unregistration and deleteLater invocation upon thread termination.
4. Clean shutdown_all joining and clearing all active/retired threads.
5. Singleton accessibility via get_worker_manager().
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock

from PySide6.QtCore import QObject, QThread

from readgoblin.ui.worker_manager import WorkerLifecycleManager, get_worker_manager


class FastWorker(QThread):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.stopped = False

    def cancel(self) -> None:
        self.stopped = True

    def run(self) -> None:
        # Finishes immediately
        pass


class SlowWorker(QThread):
    def __init__(self, duration: float = 0.2, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.duration = duration
        self.stop_requested = False

    def request_stop(self) -> None:
        self.stop_requested = True

    def run(self) -> None:
        # Keeps running for at least duration to simulate slow network/cancellation
        time.sleep(self.duration)


def test_manager_initial_state():
    mgr = WorkerLifecycleManager()
    assert mgr.retired_workers == []


def test_polymorphic_cancellation():
    mgr = WorkerLifecycleManager()

    # 1. Worker with cancel()
    w_cancel = MagicMock()
    del w_cancel.request_stop
    del w_cancel.stop
    mgr.cancel_worker(w_cancel)
    w_cancel.cancel.assert_called_once()

    # 2. Worker with request_stop()
    w_request = MagicMock()
    del w_request.cancel
    del w_request.stop
    mgr.cancel_worker(w_request)
    w_request.request_stop.assert_called_once()

    # 3. Worker with stop()
    w_stop = MagicMock()
    del w_stop.cancel
    del w_stop.request_stop
    mgr.cancel_worker(w_stop)
    w_stop.stop.assert_called_once()

    # 4. None and objects without methods
    mgr.cancel_worker(None)
    mgr.cancel_worker(object())


def test_retire_already_stopped_worker(qapp):
    mgr = WorkerLifecycleManager()
    worker = FastWorker()
    # Not started yet (isRunning is False)
    mgr.retire_worker(worker)
    assert worker not in mgr.retired_workers


def test_retire_fast_terminating_worker(qapp):
    mgr = WorkerLifecycleManager()
    worker = FastWorker()
    worker.start()
    worker.wait()  # Ensure finished
    mgr.retire_worker(worker, timeout_ms=200)
    assert worker not in mgr.retired_workers


def test_retire_slow_worker_retention_and_auto_cleanup(qapp, qtbot):
    mgr = WorkerLifecycleManager()
    worker = SlowWorker(duration=0.25)
    worker.start()

    # Retire with small timeout so worker is still running
    mgr.retire_worker(worker, timeout_ms=10)

    # If still executing, must be retained in retired_workers
    if worker.isRunning():
        assert worker in mgr.retired_workers
        try:
            with qtbot.waitSignal(worker.finished, timeout=5000):
                pass
        except Exception:
            pass

    worker.wait(5000)
    qtbot.waitUntil(lambda: worker not in mgr.retired_workers, timeout=5000)


def test_shutdown_all_cancels_and_joins(qapp):
    mgr = WorkerLifecycleManager()
    workers = [SlowWorker(duration=0.5) for _ in range(3)]
    for w in workers:
        w.start()
        # Add to retention list directly
        mgr.retire_worker(w, timeout_ms=10)

    assert len(mgr.retired_workers) == 3

    # Shutdown should signal stop and wait for all of them
    mgr.shutdown_all(timeout_ms=1000)

    for w in workers:
        assert not w.isRunning()
        assert w.stop_requested is True

    assert mgr.retired_workers == []


def test_global_manager_singleton():
    mgr1 = get_worker_manager()
    mgr2 = get_worker_manager()
    assert mgr1 is mgr2
    assert isinstance(mgr1, WorkerLifecycleManager)


def test_retire_export_audio_worker_cleanup_on_finish_and_cancel(qapp, qtbot, tmp_path):
    """
    Verify that ExportAudioWorker does not shadow QThread.finished,
    and that WorkerLifecycleManager successfully unregisters and reaps the worker
    both upon completion and upon cancellation without leaking into _retired.
    """
    from readgoblin.speech.base import Voice
    from readgoblin.ui.workers import ExportAudioWorker

    class DummySlowEngine:
        def synthesize_wav(self, text, voice, speed=1.0, **kwargs):
            import io, wave, time
            time.sleep(0.05)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(22050)
                w.writeframes(b"\x00\x00" * 100)
            return buf.getvalue()

    mgr = WorkerLifecycleManager()
    dummy_voice = Voice("v1", "Voice 1", "es", "dummy", True)
    out_file = tmp_path / "test_lifecycle.wav"

    worker = ExportAudioWorker(
        DummySlowEngine,
        dummy_voice,
        ["Sentence 1", "Sentence 2"],
        str(out_file),
    )

    # 1. Normal run: start and retire while running
    worker.start()
    mgr.retire_worker(worker, timeout_ms=5)

    if worker.isRunning():
        assert worker in mgr.retired_workers
    # Poll instead of waiting for one signal: the thread may finish (and emit) before a waiter is armed.
    qtbot.waitUntil(lambda: worker not in mgr.retired_workers, timeout=3000)

    qapp.processEvents()
    assert worker not in mgr.retired_workers

    # 2. Cancellation: worker cancelled while running
    out_file_cancel = tmp_path / "test_lifecycle_cancel.wav"
    worker_cancel = ExportAudioWorker(
        DummySlowEngine,
        dummy_voice,
        ["Long sentence block " * 20 for _ in range(10)],
        str(out_file_cancel),
    )
    worker_cancel.start()
    time.sleep(0.02)  # Ensure thread has begun executing
    mgr.cancel_worker(worker_cancel)
    mgr.retire_worker(worker_cancel, timeout_ms=5)

    if worker_cancel.isRunning():
        assert worker_cancel in mgr.retired_workers
    # Poll instead of waiting for one signal: the thread may finish (and emit) before a waiter is armed.
    qtbot.waitUntil(lambda: worker_cancel not in mgr.retired_workers, timeout=3000)

    qapp.processEvents()
    assert worker_cancel not in mgr.retired_workers



def test_shutdown_all_terminates_worker_that_ignores_cancellation(qapp):
    """A worker that never honours cancellation is terminated, not deleted while still running."""
    from PySide6.QtCore import QThread

    class StubbornWorker(QThread):
        def run(self):
            self.msleep(20000)

    mgr = WorkerLifecycleManager()
    w = StubbornWorker()
    w.start()
    mgr.retire_worker(w, timeout_ms=10)
    assert w.isRunning()
    mgr.shutdown_all(timeout_ms=50)
    assert not w.isRunning()
    assert mgr.retired_workers == []
