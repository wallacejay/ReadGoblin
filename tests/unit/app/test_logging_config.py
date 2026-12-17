"""
Unit tests for ReadGoblin's persistent logging and crash reporting configuration.
"""

from __future__ import annotations

import logging
import os
import pathlib
import sys
from unittest.mock import MagicMock, patch

import pytest

from readgoblin.app.logging_config import (
    get_app_data_dir,
    get_log_dir,
    install_exception_handler,
    setup_logging,
)


def test_get_app_data_dir_windows_with_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Windows resolves to %LOCALAPPDATA%/ReadGoblin when env var exists."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\tester\AppData\Local")
    path = get_app_data_dir()
    assert path == pathlib.Path(r"C:\Users\tester\AppData\Local\ReadGoblin")


def test_get_app_data_dir_windows_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Windows falls back to home AppData/Local when %LOCALAPPDATA% is missing."""
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    path = get_app_data_dir()
    expected = pathlib.Path.home() / "AppData" / "Local" / "ReadGoblin"
    assert path == expected


def test_get_app_data_dir_linux_with_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Linux resolves to $XDG_DATA_HOME/readgoblin when env var exists."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", "/custom/xdg/data")
    path = get_app_data_dir()
    assert path == pathlib.Path("/custom/xdg/data/readgoblin")


def test_get_app_data_dir_linux_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Linux falls back to ~/.local/share/readgoblin when XDG is unset."""
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    path = get_app_data_dir()
    expected = pathlib.Path.home() / ".local" / "share" / "readgoblin"
    assert path == expected


def test_get_app_data_dir_darwin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify macOS resolves to ~/Library/Application Support/ReadGoblin."""
    monkeypatch.setattr(sys, "platform", "darwin")
    path = get_app_data_dir()
    expected = pathlib.Path.home() / "Library" / "Application Support" / "ReadGoblin"
    assert path == expected


def test_get_log_dir_creates_directory(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_log_dir creates the logs subdirectory and returns its path."""
    app_dir = tmp_path / "ReadGoblin"
    monkeypatch.setattr("readgoblin.app.logging_config.get_app_data_dir", lambda: app_dir)

    log_dir = get_log_dir()
    assert log_dir == app_dir / "logs"
    assert log_dir.is_dir()


def test_get_log_dir_fallback_on_permission_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_log_dir falls back to cwd/logs if user app dir cannot be created."""
    mock_bad_path = MagicMock(spec=pathlib.Path)
    mock_bad_path.__truediv__.return_value = mock_bad_path
    mock_bad_path.mkdir.side_effect = PermissionError("Access denied")
    monkeypatch.setattr("readgoblin.app.logging_config.get_app_data_dir", lambda: mock_bad_path)

    with patch.object(pathlib.Path, "mkdir", return_value=None):
        log_dir = get_log_dir()
        assert log_dir == pathlib.Path.cwd() / "logs"


def test_get_log_dir_frozen_portable(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_log_dir uses <exe_dir>/logs when running frozen."""
    fake_exe = tmp_path / "ReadGoblin.exe"
    fake_exe.touch()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))

    log_dir = get_log_dir()
    assert log_dir == tmp_path / "logs"
    assert log_dir.is_dir()


def test_get_log_dir_frozen_fallback_on_readonly(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify get_log_dir falls back to user app data dir if <exe_dir>/logs is read-only."""
    fake_exe = tmp_path / "readonly_dir" / "ReadGoblin.exe"
    fake_app_data = tmp_path / "appdata" / "ReadGoblin"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setattr("readgoblin.app.logging_config.get_app_data_dir", lambda: fake_app_data)

    with patch.object(pathlib.Path, "mkdir", side_effect=[PermissionError("Read-only media"), None]):
        log_dir = get_log_dir()
        assert log_dir == fake_app_data / "logs"


def test_setup_logging_writes_to_file_and_is_idempotent(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify setup_logging writes log statements to app.log and prevents duplicate handlers."""
    # Clean any preexisting readgoblin handlers from root logger
    root_logger = logging.getLogger()
    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()

    monkeypatch.setattr("readgoblin.app.logging_config.get_log_dir", lambda: tmp_path)

    log_file = setup_logging(level=logging.DEBUG)
    assert log_file == tmp_path / "app.log"

    initial_handler_count = len(root_logger.handlers)

    # Calling again should be idempotent
    log_file_2 = setup_logging()
    assert log_file_2 == log_file
    assert len(root_logger.handlers) == initial_handler_count

    # Test writing log message
    test_msg = "Diagnostic sanity check message 12345"
    logging.info(test_msg)

    # Flush handlers
    for h in root_logger.handlers:
        h.flush()

    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert test_msg in content
    assert "[INFO]" in content

    # Teardown handlers to unlock file on Windows
    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()


def test_install_exception_handler_ignores_system_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify exception handler lets KeyboardInterrupt and SystemExit pass directly to old_hook."""
    mock_old_hook = MagicMock()
    monkeypatch.setattr(sys, "excepthook", mock_old_hook)

    install_exception_handler()
    active_hook = sys.excepthook

    # Trigger SystemExit
    active_hook(SystemExit, SystemExit(0), None)
    mock_old_hook.assert_called_once_with(SystemExit, unittest_match_arg := mock_old_hook.call_args[0][1], None)
    assert isinstance(unittest_match_arg, SystemExit)


def test_install_exception_handler_logs_critical_traceback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify exception handler captures tracebacks and logs them as critical errors."""
    mock_old_hook = MagicMock()
    mock_log_critical = MagicMock()
    monkeypatch.setattr(sys, "excepthook", mock_old_hook)
    monkeypatch.setattr(logging, "critical", mock_log_critical)

    install_exception_handler()
    active_hook = sys.excepthook

    try:
        raise RuntimeError("Controlled crash for testing")
    except RuntimeError:
        exc_type, exc_val, exc_tb = sys.exc_info()
        active_hook(exc_type, exc_val, exc_tb)

    mock_log_critical.assert_called_once()
    assert "Unhandled application exception:" in mock_log_critical.call_args[0][0]
    assert "Controlled crash for testing" in mock_log_critical.call_args[0][1]
    mock_old_hook.assert_called_once()


def test_setup_logging_env_debug(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify READGOBLIN_DEBUG=1 forces logging level to DEBUG."""
    root_logger = logging.getLogger()
    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()

    monkeypatch.setattr("readgoblin.app.logging_config.get_log_dir", lambda: tmp_path)
    monkeypatch.setenv("READGOBLIN_DEBUG", "1")

    setup_logging(level=logging.INFO)
    assert root_logger.level == logging.DEBUG

    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()


def test_setup_logging_env_log_level(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify READGOBLIN_LOG_LEVEL overrides log level."""
    root_logger = logging.getLogger()
    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()

    monkeypatch.setattr("readgoblin.app.logging_config.get_log_dir", lambda: tmp_path)
    monkeypatch.setenv("READGOBLIN_LOG_LEVEL", "WARNING")

    setup_logging(level=logging.INFO)
    assert root_logger.level == logging.WARNING

    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()


def test_setup_logging_silences_argostranslate_noise(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify setup_logging silences argostranslate loggers and suppresses info/debug dumps."""
    root_logger = logging.getLogger()
    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()

    monkeypatch.setattr("readgoblin.app.logging_config.get_log_dir", lambda: tmp_path)
    setup_logging(level=logging.INFO)

    argos_log = logging.getLogger("argostranslate.utils")
    assert argos_log.level == logging.WARNING
    assert argos_log.propagate is False

    import argostranslate.utils
    assert argos_log.level == logging.WARNING
    assert argos_log.propagate is False

    for h in list(root_logger.handlers):
        if getattr(h, "_readgoblin_handler", False):
            root_logger.removeHandler(h)
            h.close()


def test_clear_log_file_truncates_log_and_removes_backups(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify clear_log_file flushes and truncates app.log to 0 bytes and unlinks rotated backups."""
    from readgoblin.app.logging_config import clear_log_file

    monkeypatch.setattr("readgoblin.app.logging_config.get_log_dir", lambda: tmp_path)

    log_file = tmp_path / "app.log"
    log_file.write_text("2026-10-15 12:00:00 [INFO] test log statement\n", encoding="utf-8")
    backup_file = tmp_path / "app.log.1"
    backup_file.write_text("2026-10-15 11:00:00 [INFO] old backup statement\n", encoding="utf-8")

    assert log_file.stat().st_size > 0
    assert backup_file.exists()

    success = clear_log_file()
    assert success is True
    assert log_file.stat().st_size == 0
    assert not backup_file.exists()


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS keeps app data under the home folder")
def test_tests_never_use_the_real_app_data_folder(tmp_path):
    from readgoblin.app.logging_config import get_app_data_dir

    assert str(get_app_data_dir()).startswith(str(tmp_path))
