"""
Unit tests covering audit remediation for UI concurrency, state transitions, and setup wizard:
- AppState FINISHED -> STOPPED transition (preventing invalid PAUSED).
- WorkerLifecycleManager race condition prevention for already-finished workers.
- FirstRunSetupDialog lightweight startup imports (verifying argostranslate.package/translate are not loaded).
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
import pytest
from PySide6.QtCore import QThread

from readgoblin.app.state import AppState, PlaybackStateMachine
from readgoblin.ui.worker_manager import WorkerLifecycleManager


def test_state_finished_to_stopped() -> None:
    """Validate that AppState.FINISHED can transition to STOPPED, but rejects PAUSED."""
    sm = PlaybackStateMachine()
    # Transition to READY -> PLAYING -> FINISHED
    assert sm.transition(AppState.READY)
    assert sm.transition(AppState.PLAYING)
    assert sm.transition(AppState.FINISHED)
    assert sm.state == AppState.FINISHED

    # PAUSED from FINISHED must be rejected
    assert not sm.transition(AppState.PAUSED)
    assert sm.state == AppState.FINISHED

    # STOPPED from FINISHED must succeed
    assert sm.transition(AppState.STOPPED)
    assert sm.state == AppState.STOPPED


def test_worker_manager_retire_already_finished() -> None:
    """Validate that WorkerLifecycleManager immediately retires and does not retain a thread that is already finished (duck typing)."""
    mgr = WorkerLifecycleManager()

    class MockWorker:
        def __init__(self):
            self._is_finished = True
            self.deleted = False
            self.finished = self

        def isRunning(self):
            return False

        def isFinished(self):
            return self._is_finished

        def wait(self, ms):
            return True

        def cancel(self):
            pass

        def connect(self, callback):
            pass

        def deleteLater(self):
            self.deleted = True

    worker = MockWorker()
    mgr.retire_worker(worker, timeout_ms=50)

    assert worker not in mgr.retired_workers
    assert worker.deleted


def test_worker_manager_retire_real_qthread_already_finished(qapp) -> None:
    """
    Validate that WorkerLifecycleManager safely retires a real PySide6 QThread that has
    already finished prior to retire_worker() connection.

    Uses thread.start() followed by thread.wait() to guarantee isFinished() is True.
    Note: This tests that an already-finished worker is retired immediately and not leaked,
    though it does not simulate the sub-microsecond OS scheduler race between connect()
    and the isFinished() check.
    """
    mgr = WorkerLifecycleManager()

    class FastQThread(QThread):
        def run(self):
            pass  # Terminate immediately

    thread = FastQThread()
    thread.start()
    assert thread.wait(2000), "Thread did not finish in time"
    assert thread.isFinished()

    mgr.retire_worker(thread, timeout_ms=100)
    assert thread not in mgr.retired_workers


def test_first_run_setup_dialog_no_heavy_import() -> None:
    """
    Validate in a clean subprocess that instantiating FirstRunSetupDialog and
    calling _is_translation_installed does not load heavy translation engines
    (argostranslate.package, argostranslate.translate, ctranslate2, torch, stanza).
    """
    code = """
import sys
from PySide6.QtWidgets import QApplication

app = QApplication([])
from readgoblin.ui.first_run_setup_dialog import FirstRunSetupDialog

# 1. Instantiate the dialog properly with real instance
dialog = FirstRunSetupDialog()

# 2. Invoke translation check
res = dialog._is_translation_installed("en", "es")

# 3. Assert exact heavy packages are NOT imported into sys.modules
heavy_engines = [
    "argostranslate.package",
    "argostranslate.translate",
    "ctranslate2",
    "torch",
    "stanza",
]
loaded = [m for m in heavy_engines if m in sys.modules]
if loaded:
    print(f"FAILED: Heavy translation modules loaded: {loaded}")
    sys.exit(1)

print("SUCCESS: No heavy translation packages loaded during dialog instantiation or check")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, f"Subprocess failed:\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}"
    assert "SUCCESS:" in result.stdout
