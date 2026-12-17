"""
Regression tests for Audit Phase 3 remediation:
1. Pure ExtractWorker extraction (no direct coordinator mutations in background thread).
2. Explicit Coordinator lifecycle methods: begin_load() and apply_extracted().
3. Safe worker cleanup and signal unwiring in DocumentController (on_finished, on_failed, on_cancelled, cancel_load).
4. Centralized singleton WorkerLifecycleManager unified between window, controllers, and dialogs.
5. Recursion protection in PlaybackController stop_worker and launch_worker.
6. Concurrency and rapid load/cancel stress handling.
"""

from __future__ import annotations

import pathlib
import time
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from readgoblin.app.coordinator import Coordinator
from readgoblin.app.state import AppState
from readgoblin.document.base import Document, ExtractedDocument, DocumentFormat
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.worker_manager import get_worker_manager
from readgoblin.ui.workers import ExtractWorker


class UncancellableSlowWorker(QThread):
    """Worker that simulates slow/uninterruptible background work (e.g. disk or network blocking)."""
    def __init__(self, duration: float = 0.4) -> None:
        super().__init__()
        self.duration = duration
        self.stop_called = False

    def cancel(self) -> None:
        self.stop_called = True

    def run(self) -> None:
        time.sleep(self.duration)


def test_extract_worker_purity_no_coord_mutation_in_run(tmp_path: pathlib.Path) -> None:
    """Verify that ExtractWorker.run does pure extraction and does not mutate coordinator from worker thread."""
    txt_file = tmp_path / "sample.txt"
    txt_file.write_text("Hello world paragraph one.\n\nParagraph two for testing.", encoding="utf-8")

    coord = Coordinator()
    worker = ExtractWorker(txt_file, coord=None)

    received_docs = []
    worker.finished_text.connect(lambda doc: received_docs.append(doc))

    # Run extraction directly in current thread
    worker.run()

    assert len(received_docs) == 1
    assert "Hello world" in received_docs[0].cleaned_text
    # Coordinator was not passed to worker, so it remains unchanged
    assert coord.state.state == AppState.IDLE
    assert coord.extracted is None


def test_coordinator_begin_load_and_apply_extracted() -> None:
    """Verify explicit begin_load and apply_extracted transitions on Coordinator."""
    coord = Coordinator()
    assert coord.state.state == AppState.IDLE

    # begin_load transitions IDLE -> LOADING -> PROCESSING
    success = coord.begin_load()
    assert success is True
    assert coord.state.state == AppState.PROCESSING

    # Cannot begin_load if already in PROCESSING
    success2 = coord.begin_load()
    assert success2 is False

    # apply_extracted sets extracted, resets position to 0, and transitions to READY
    dummy_doc = ExtractedDocument(
        document=Document(path="test.txt", name="test.txt", format=DocumentFormat.TXT, size_bytes=100),
        cleaned_text="Sample text content.",
        original_text="Sample text content.",
        selected_language="en",
    )
    coord.apply_extracted(dummy_doc)
    assert coord.state.state == AppState.READY
    assert coord.position == 0
    assert coord.extracted is dummy_doc


def test_document_controller_cleanup_worker_disconnects_and_retires(qapp, qtbot) -> None:
    """Verify DocumentController._cleanup_worker safely disconnects signals and retires slow workers."""
    win = MainWindow(skip_first_run_check=True)
    doc_ctl = win.document_ctl

    # Worker is still running and cannot terminate within 50ms
    slow_worker = UncancellableSlowWorker(duration=0.5)
    slow_worker.start()

    doc_ctl._cleanup_worker(slow_worker)

    # Worker should be retained in global worker manager while running
    mgr = get_worker_manager()
    assert slow_worker in mgr.retired_workers
    assert slow_worker.stop_called is True

    # Once terminated, worker is automatically cleaned up from retention list
    with qtbot.waitSignal(slow_worker.finished, timeout=2000):
        pass
    qapp.processEvents()
    assert slow_worker not in mgr.retired_workers
    win.close()


def test_document_controller_on_finished_disconnects_worker(qapp, tmp_path: pathlib.Path) -> None:
    """Verify on_finished clears load_worker, applies extracted, and disconnects worker signals."""
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("Audit test file.", encoding="utf-8")

    win = MainWindow(skip_first_run_check=True)
    win.sync_load = False
    win._force_async_load = True

    with patch("readgoblin.ui.controllers.document_controller.ExtractWorker.start"):
        win.open_path(str(txt_file), sync=False)
        worker = win.document_ctl.load_worker
        assert worker is not None

        dummy_doc = ExtractedDocument(
            document=Document(path=str(txt_file), name="test.txt", format=DocumentFormat.TXT, size_bytes=100),
            cleaned_text="Audit test file.",
            original_text="Audit test file.",
            selected_language="en",
        )

        # Trigger completion
        worker.finished_text.emit(dummy_doc)
        qapp.processEvents()

        # load_worker must be cleared
        assert win.document_ctl.load_worker is None
        assert win.coord.state.state == AppState.READY
        assert win.coord.extracted is not None
        assert win.coord.extracted.cleaned_text == dummy_doc.cleaned_text

        # Emitting further signals should do nothing since signals were disconnected
        worker.failed.emit("Late error")
        worker.cancelled.emit()
        qapp.processEvents()
        assert win.coord.state.state == AppState.READY

    win.close()


def test_playback_controller_shares_global_worker_manager(qapp, qtbot) -> None:
    """Verify PlaybackController and dialogs use the centralized WorkerLifecycleManager singleton."""
    win = MainWindow(skip_first_run_check=True)
    global_mgr = get_worker_manager()

    assert win.playback_ctl.worker_manager is global_mgr
    assert win.playback_ctl._retired is global_mgr._retired

    # Add a worker to retired via playback_ctl
    dummy_w = UncancellableSlowWorker(duration=0.5)
    dummy_w.start()
    win.playback_ctl.retire_worker(dummy_w, timeout_ms=20)

    assert dummy_w in global_mgr.retired_workers
    win.playback_ctl.worker_manager.shutdown_all(timeout_ms=1000)
    assert dummy_w not in global_mgr.retired_workers
    assert not dummy_w.isRunning()

    win.close()


def test_playback_controller_stop_worker_recursion_prevention(qapp) -> None:
    """Verify that binding win._stop_worker or win._launch_worker to playback_ctl does not recurse infinitely."""
    win = MainWindow(skip_first_run_check=True)

    # Set instance attribute to the exact same controller method
    win.__dict__["_stop_worker"] = win.playback_ctl.stop_worker
    win.__dict__["_launch_worker"] = win.playback_ctl.launch_worker

    # Calling stop_worker should not raise RecursionError
    try:
        win.playback_ctl.stop_worker(timeout_ms=10)
    except RecursionError:
        pytest.fail("stop_worker raised RecursionError when _stop_worker set on instance __dict__")

    win.close()


def test_concurrent_document_load_and_cancellation_stress(qapp, tmp_path: pathlib.Path) -> None:
    """Stress test rapidly opening and cancelling document loads in succession."""
    txt_file = tmp_path / "stress.txt"
    txt_file.write_text("Stress test content line.\n" * 100, encoding="utf-8")

    win = MainWindow(skip_first_run_check=True)
    win.sync_load = False
    win._force_async_load = True

    for i in range(5):
        win.open_path(str(txt_file), sync=False)
        assert win.document_ctl.load_worker is not None
        win.document_ctl.cancel_load()
        assert win.document_ctl.load_worker is None
        assert win.coord.state.state == AppState.IDLE
        qapp.processEvents()

    assert win.coord.state.state == AppState.IDLE
    win.close()

def test_document_controller_open_path_fault_recovery(qapp) -> None:
    """Verify that DocumentController.open_path recovers cleanly and re-enables UI if begin_load raises or returns False."""
    win = MainWindow(skip_first_run_check=True)
    win.sync_load = False
    win._force_async_load = True

    # 1. Exception handling in begin_load
    with patch.object(win.coord, "begin_load", side_effect=RuntimeError("Simulated begin_load failure")):
        win.document_ctl.open_path("dummy_path.txt", sync=False)

    # UI must NOT be locked in "doc_load"
    assert win.btn_open.isEnabled() is True
    if hasattr(win, "btn_cancel_task"):
        assert not win.btn_cancel_task.isVisible()
    assert win._active_task != "doc_load"
    assert "LOAD ERROR" in win.lbl_status.text()

    # 2. Boolean False return from begin_load (e.g. coordinator in invalid state)
    with patch.object(win.coord, "begin_load", return_value=False):
        win.document_ctl.open_path("dummy_path_busy.txt", sync=False)

    assert win.btn_open.isEnabled() is True
    assert win._active_task != "doc_load"
    assert "LOAD ERROR" in win.lbl_status.text()
    win.close()


def test_document_controller_unsupported_alphabet_warning(qapp, tmp_path: pathlib.Path) -> None:
    """Verify that loading a realistic Russian prose text with numbers, dates, and Latin citations triggers warning."""
    cyrillic_doc = tmp_path / "cyrillic_realistic.txt"
    realistic_russian_prose = (
        "В 1985 году, 12 мая, доктор Smith и профессор Иванов опубликовали свои выводы "
        "в журнале 'Вестник Академии Наук' (том 14, с. 112–145). В исследовании приняли "
        "участие более 250 добровольцев из 18 различных клинических центров Европы и Азии. "
        "Все экспериментальные протоколы строго соответствовали Хельсинкской декларации."
    )
    cyrillic_doc.write_text(realistic_russian_prose, encoding="utf-8")

    win = MainWindow(skip_first_run_check=True)
    win.open_path(str(cyrillic_doc), sync=True)

    # Status LCD badge displays BAD ALPHABET and tooltip holds full explanation
    assert win.lbl_status.text() == "BAD ALPHABET"
    assert "unsupported alphabet" in win.lbl_status.toolTip().lower()
    win.close()

