"""
Unit tests for high-performance QPdfDocument extraction, ExtractWorker progress/cancellation,
and MainWindow LCD display feedback during asynchronous document ingestion.
"""

from __future__ import annotations

import pathlib
import time
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from readgoblin.app.coordinator import Coordinator
from readgoblin.app.errors import OperationCancelledError
from readgoblin.app.state import AppState
from readgoblin.document.pdf_reader import PdfReader
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.workers import ExtractWorker


def test_pdf_reader_fast_qtpdf_extraction(fixtures_path: pathlib.Path, qapp) -> None:
    """Validate that PdfReader uses QPdfDocument to extract text accurately and quickly."""
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    progress_events: list[tuple[int, int]] = []

    def on_progress(cur: int, tot: int) -> None:
        progress_events.append((cur, tot))

    reader = PdfReader()
    extracted = reader.read(pdf_path, progress_callback=on_progress)

    assert extracted is not None
    assert extracted.document.format.value == "pdf"
    assert len(extracted.cleaned_text) > 0
    assert len(progress_events) > 0
    # Last event should match total
    assert progress_events[-1][0] == progress_events[-1][1]


def test_pdf_reader_cancellation(fixtures_path: pathlib.Path, qapp) -> None:
    """Ensure that setting is_cancelled halts PdfReader immediately with OperationCancelledError."""
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    reader = PdfReader()
    with pytest.raises(OperationCancelledError):
        reader.read(pdf_path, is_cancelled=lambda: True)


def test_extract_worker_progress_and_completion(fixtures_path: pathlib.Path, qapp) -> None:
    """Verify that ExtractWorker runs in background and emits progress and finished_text signals."""
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    coord = Coordinator()
    worker = ExtractWorker(pdf_path, coord=coord)

    progress_received: list[tuple[int, int]] = []
    finished_docs: list[object] = []

    worker.progress.connect(lambda c, t: progress_received.append((c, t)))
    worker.finished_text.connect(lambda doc: finished_docs.append(doc))

    worker.start()
    t_end = time.time() + 3.0
    while worker.isRunning() and time.time() < t_end:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert len(finished_docs) == 1
    assert len(progress_received) > 0
    assert coord.state.state == AppState.READY


def test_extract_worker_cancellation(fixtures_path: pathlib.Path, qapp) -> None:
    """Verify that canceling ExtractWorker emits cancelled signal and halts."""
    pdf_path = fixtures_path / "mock_scientific_article.pdf"
    if not pdf_path.exists():
        pytest.skip("mock_scientific_article.pdf fixture not available")

    coord = Coordinator()
    worker = ExtractWorker(pdf_path, coord=coord)

    cancelled_called = []
    worker.cancelled.connect(lambda: cancelled_called.append(True))

    worker.cancel()
    worker.start()
    t_end = time.time() + 2.0
    while worker.isRunning() and time.time() < t_end:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert len(cancelled_called) == 1
    assert coord.state.state == AppState.IDLE


def test_main_window_async_load_and_cancel_button(fixtures_path: pathlib.Path, qapp) -> None:
    """Verify that MainWindow manages btn_cancel_task and LCD display in async mode."""
    txt_path = fixtures_path / "sample.txt"
    if not txt_path.exists():
        pytest.skip("sample.txt fixture not available")

    win = MainWindow()
    win._force_async_load = True

    win.open_path(str(txt_path))

    # Wait for completion if still running
    t_end = time.time() + 2.0
    while win.document_ctl.load_worker is not None and win.document_ctl.load_worker.isRunning() and time.time() < t_end:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert win.btn_cancel_task.isHidden()
    assert win.preview.original_edit.toPlainText() != ""


def test_main_window_cancel_active_load(fixtures_path: pathlib.Path, qapp) -> None:
    """Test clicking btn_cancel_task cancels loading and restores clean IDLE state."""
    txt_path = fixtures_path / "sample.txt"
    if not txt_path.exists():
        pytest.skip("sample.txt fixture not available")

    win = MainWindow()
    win._force_async_load = True

    win.open_path(str(txt_path))
    assert hasattr(win.document_ctl, "load_worker")

    # Cancel via common header button
    win._on_cancel_task_clicked()

    assert win.document_ctl.load_worker is None
    assert win.btn_cancel_task.isHidden()
    assert win.coord.state.state == AppState.IDLE
