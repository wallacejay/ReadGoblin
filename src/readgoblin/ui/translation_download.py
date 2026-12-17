"""Background download of translation models, independent of any window.

Purpose:
    A translation model keeps downloading and installing when the Translation Model Manager is
    closed, like voices do with ``VoiceDownloadManager``. The dialog only shows the progress of the
    download held here, and the main window is told when it ends. One model is downloaded at a time.

Signals:
    started(from_code, to_code, title), progress(percent, downloaded, total), status(message),
    installing(): the download is done and the model is being unpacked (it cannot be interrupted),
    finished(from_code, to_code, success, error): error is "" on success and "cancelled" when the
    user cancelled.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal

from readgoblin.ui.workers import DownloadTranslateModelWorker

logger = logging.getLogger(__name__)

CANCELLED = "cancelled"


class TranslationDownloadManager(QObject):
    """Owns the running translation-model download and relays its progress."""

    started = Signal(str, str, str)
    progress = Signal(int, str, str)
    status = Signal(str)
    installing = Signal()
    finished = Signal(str, str, bool, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._worker: DownloadTranslateModelWorker | None = None
        self._key: tuple[str, str] | None = None
        self._title = ""
        self._last_progress: tuple[int, str, str] | None = None
        self._installing = False

    # --- State ------------------------------------------------------------------------------------
    @property
    def worker(self) -> DownloadTranslateModelWorker | None:
        return self._worker

    def is_active(self) -> bool:
        return self._worker is not None

    def key(self) -> tuple[str, str] | None:
        return self._key

    def title(self) -> str:
        return self._title

    def last_progress(self) -> tuple[int, str, str] | None:
        return self._last_progress

    def is_installing(self) -> bool:
        return self._installing

    # --- Actions ----------------------------------------------------------------------------------
    def start(self, from_code: str, to_code: str, title: str) -> bool:
        """Start downloading a model; False when another download is running."""
        if self._worker is not None:
            return False
        worker = DownloadTranslateModelWorker(from_code, to_code, parent=None)
        self._worker = worker
        self._key = (from_code, to_code)
        self._title = title
        self._last_progress = None
        self._installing = False

        worker.progress.connect(lambda pct, dl, tot, w=worker: self._on_progress(w, pct, dl, tot))
        worker.status.connect(lambda msg, w=worker: self._on_status(w, msg))
        worker.finished_success.connect(lambda w=worker: self._end(w, True, ""))
        worker.failed.connect(lambda err, w=worker: self._end(w, False, err or "Unknown error"))
        worker.cancelled.connect(lambda w=worker: self._end(w, False, CANCELLED))
        # Safety net: a thread that ends without any of the signals above still releases the slot.
        worker.finished.connect(lambda w=worker: self._end(w, False, "The download stopped unexpectedly."))
        worker.start()
        self.started.emit(from_code, to_code, title)
        return True

    def cancel(self) -> None:
        """Ask the running download to stop. The install step finishes first (it cannot be cut)."""
        if self._worker is not None and not self._installing:
            self._worker.cancel()

    def shutdown(self, timeout_ms: int = 1000) -> None:
        """Stop the download when the application closes."""
        worker = self._worker
        if worker is None:
            return
        self._worker = None
        self._key = None
        try:
            worker.cancel()
        except Exception:
            pass
        from readgoblin.ui.worker_manager import get_worker_manager

        get_worker_manager().retire_worker(worker, timeout_ms=timeout_ms)

    # --- Worker signals ---------------------------------------------------------------------------
    def _on_progress(self, worker, pct: int, downloaded: str, total: str) -> None:
        if worker is not self._worker:
            return
        self._last_progress = (pct, downloaded, total)
        self.progress.emit(pct, downloaded, total)

    def _on_status(self, worker, message: str) -> None:
        if worker is not self._worker:
            return
        if message.startswith("Installing") and not self._installing:
            self._installing = True
            self.installing.emit()
        self.status.emit(message)

    def _end(self, worker, success: bool, error: str) -> None:
        if worker is not self._worker:
            return
        key = self._key or ("", "")
        self._worker = None
        self._key = None
        self._installing = False
        if success:
            try:
                from readgoblin.translation.argos_translator import reset_translation_cache

                reset_translation_cache()
            except Exception as exc:
                logger.warning("Could not reset the translation cache: %s", exc)
        from readgoblin.ui.worker_manager import get_worker_manager

        get_worker_manager().retire_worker(worker, timeout_ms=200)
        self.finished.emit(key[0], key[1], success, error)


_MANAGER: TranslationDownloadManager | None = None


def get_translation_download_manager() -> TranslationDownloadManager:
    """The application-wide translation download manager."""
    global _MANAGER
    if _MANAGER is None:
        _MANAGER = TranslationDownloadManager()
    return _MANAGER


def _reset_translation_download_manager() -> None:
    """Drop the singleton (tests only)."""
    global _MANAGER
    if _MANAGER is not None:
        _MANAGER.shutdown(timeout_ms=200)
    _MANAGER = None
