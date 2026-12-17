"""
Unit tests for Win32 Job Object management.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from readgoblin.speech.win32_job import (
    assign_process_to_job,
    get_or_create_kill_on_close_job,
)


def test_win32_job_non_windows_graceful(monkeypatch):
    """Verify that on non-Windows platforms, job object functions safely no-op."""
    monkeypatch.setattr(sys, "platform", "linux")
    assert get_or_create_kill_on_close_job() is None
    assert assign_process_to_job(12345) is False
    assert assign_process_to_job(None) is False


def test_win32_job_creation_and_assignment_on_windows():
    """Verify that on Windows, a real job object is created and subprocess can be assigned."""
    if sys.platform != "win32":
        pytest.skip("Windows-only test")

    job = get_or_create_kill_on_close_job()
    assert job is not None

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(0.5)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert hasattr(proc, "_handle")
        assigned = assign_process_to_job(proc._handle)
        assert assigned is True
    finally:
        proc.kill()
        proc.wait(timeout=1.0)
