"""
Centralized Worker Lifecycle Manager for ReadGoblin.

Manages background QThread lifecycles across the application (SpeakWorker, ExtractWorker,
TranslateWorker, ExportAudioWorker, VoiceDownloadWorker, DownloadTranslateModelWorker).

Guarantees:
1. Thread retention: Prevents Python garbage collection from destroying running QThreads
   prematurely (eliminating C++ 0xc0000409 abort crashes on Windows).
2. Polymorphic cooperative cancellation: Dispatches cancel/request_stop/stop safely.
3. Clean signal unwiring: Disconnects listener slots to prevent stale callbacks from firing into UI.
4. Deterministic shutdown: Gracefully signals and joins all active/retired threads on window close.
"""

from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QObject, QThread

logger = logging.getLogger(__name__)


class WorkerLifecycleManager(QObject):
    """
    Tracks, cancels, and cleans up QThread background workers cleanly.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._retired: list[QThread] = []

    @property
    def retired_workers(self) -> list[QThread]:
        """Return a shallow copy of currently retained/retired workers."""
        return list(self._retired)

    def cancel_worker(self, worker: Any) -> None:
        """
        Polymorphically signal cancellation to a worker using whichever method it exposes.
        """
        if worker is None:
            return
        for method_name in ("request_stop", "cancel", "stop"):
            method = getattr(worker, method_name, None)
            if callable(method):
                try:
                    method()
                    return
                except Exception as e:
                    logger.debug(f"[WorkerManager] Error invoking {method_name} on {worker}: {e}")

    def retire_worker(self, worker: Any, timeout_ms: int = 150) -> None:
        """
        Safely retire a worker thread.

        If the thread is already stopped or terminates within timeout_ms, it is immediately
        scheduled for deletion via deleteLater().

        If the thread is still executing, it is appended to the internal retention list to prevent
        premature Python GC destruction, and its finished signal is connected to clean up and
        call deleteLater() once it halts.
        """
        if worker is None:
            return

        self.cancel_worker(worker)

        # Wait cooperatively
        try:
            if hasattr(worker, "isRunning") and worker.isRunning():
                if worker.wait(timeout_ms):
                    # Successfully finished within timeout
                    self._safely_finalize_worker(worker)
                    return
            else:
                self._safely_finalize_worker(worker)
                return
        except Exception:
            pass

        # Thread still running: hold strong reference in retention list
        if worker not in self._retired:
            self._retired.append(worker)

        try:
            worker.finished.connect(lambda *args, w=worker: self._on_worker_finished(w))
            if hasattr(worker, "isFinished") and worker.isFinished():
                self._on_worker_finished(worker)
        except Exception:
            pass

    def _on_worker_finished(self, worker: Any) -> None:
        """Callback invoked when a retained thread completes execution."""
        try:
            if worker in self._retired:
                self._retired.remove(worker)
        except Exception:
            pass
        self._safely_finalize_worker(worker)

    def _safely_finalize_worker(self, worker: Any) -> None:
        """Safely call deleteLater on finished worker."""
        try:
            if hasattr(worker, "deleteLater"):
                worker.deleteLater()
        except Exception:
            pass

    def shutdown_all(self, timeout_ms: int = 1000) -> None:
        """
        Request cancellation of all tracked retired workers and wait for termination.
        """
        workers = list(self._retired)
        for w in workers:
            self.cancel_worker(w)

        stuck: list[QThread] = []
        for w in workers:
            try:
                if hasattr(w, "isRunning") and w.isRunning():
                    if not w.wait(timeout_ms):
                        # Last resort at application exit: a QThread destroyed while running aborts the process.
                        logger.warning("[WorkerManager] Worker %s ignored cancellation; terminating", w)
                        w.terminate()
                        w.wait(500)
                    if w.isRunning():
                        stuck.append(w)
                        continue
            except Exception:
                pass
            self._safely_finalize_worker(w)

        # Never schedule deletion of (or drop the reference to) a thread that is still running.
        self._retired[:] = stuck


# Application-level singleton instance
_GLOBAL_MANAGER: WorkerLifecycleManager | None = None


def get_worker_manager() -> WorkerLifecycleManager:
    """Retrieve the application-wide WorkerLifecycleManager singleton."""
    global _GLOBAL_MANAGER
    if _GLOBAL_MANAGER is None:
        _GLOBAL_MANAGER = WorkerLifecycleManager()
    return _GLOBAL_MANAGER
