"""
Logging configuration and crash diagnostics for ReadGoblin.

Provides persistent file logging with automatic rotation and a global
unhandled exception hook that captures tracebacks to disk and presents
a user-friendly Qt error dialog across Windows and Linux.
"""

from __future__ import annotations

import logging
import os
import pathlib
import sys


def get_app_data_dir() -> pathlib.Path:
    """
    Get the platform-appropriate application data and logs directory.

    Returns:
        Path to application data directory:
        - Windows: %LOCALAPPDATA%/ReadGoblin (fallback: ~/AppData/Local/ReadGoblin)
        - macOS: ~/Library/Application Support/ReadGoblin
        - Linux / BSD: $XDG_DATA_HOME/readgoblin (fallback: ~/.local/share/readgoblin)
    """
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base = pathlib.Path(local_app_data)
        else:
            base = pathlib.Path.home() / "AppData" / "Local"
        return base / "ReadGoblin"
    elif sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "Application Support" / "ReadGoblin"
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        if xdg_data:
            base = pathlib.Path(xdg_data)
        else:
            base = pathlib.Path.home() / ".local" / "share"
        return base / "readgoblin"


def get_log_dir() -> pathlib.Path:
    """
    Resolve and ensure existence of the directory dedicated to application logs.

    In portable frozen mode, attempts to write to <exe_dir>/logs first.
    If that fails or if not frozen, falls back to the system user directory (%LOCALAPPDATA%).

    Returns:
        Path to the logs directory.
    """
    if getattr(sys, "frozen", False):
        try:
            exe_dir = pathlib.Path(sys.executable).resolve().parent
            portable_log = exe_dir / "logs"
            portable_log.mkdir(parents=True, exist_ok=True)
            test_file = portable_log / ".write_test"
            test_file.touch()
            test_file.unlink(missing_ok=True)
            return portable_log
        except Exception:
            pass

    log_dir = get_app_data_dir() / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        # Fallback to current working directory if user directory is inaccessible
        log_dir = pathlib.Path.cwd() / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def setup_logging(level: int = logging.INFO) -> pathlib.Path:
    """
    Initialize persistent file and console logging for ReadGoblin.

    Purpose:
        Configures a 2 MB rotating file handler in the platform's local app data
        directory alongside a stderr console handler. Idempotent: safe to call
        multiple times without duplicating log entries.

    Args:
        level: Minimum logging level (default: logging.INFO).

    Returns:
        Path to the active log file (app.log).
    """
    # Developer override via environment variables
    env_debug = os.environ.get("READGOBLIN_DEBUG", "").lower() in ("1", "true", "yes")
    env_level = os.environ.get("READGOBLIN_LOG_LEVEL", "").upper()
    if env_debug:
        level = logging.DEBUG
    elif env_level and hasattr(logging, env_level):
        resolved_level = getattr(logging, env_level)
        if isinstance(resolved_level, int):
            level = resolved_level

    log_dir = get_log_dir()
    log_file = log_dir / "app.log"

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Avoid adding duplicate handlers if already configured
    if any(getattr(h, "_readgoblin_handler", False) for h in root_logger.handlers):
        return log_file

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 1. Rotating File Handler (2 MB max per file, 2 backups)
    try:
        from logging.handlers import RotatingFileHandler

        file_handler = RotatingFileHandler(
            str(log_file),
            maxBytes=2 * 1024 * 1024,
            backupCount=2,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        file_handler._readgoblin_handler = True
        root_logger.addHandler(file_handler)
    except Exception as e:
        sys.stderr.write(f"Warning: Could not initialize log file at {log_file}: {e}\n")

    # 2. Console Stream Handler (stdout/stderr for developer sessions)
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)
    console_handler._readgoblin_handler = True
    root_logger.addHandler(console_handler)

    # Silence overly verbose third-party loggers (e.g. Argos Translate token & beam dumps)
    try:
        import argostranslate.utils

        argostranslate.utils.logger.setLevel(logging.WARNING)
        argostranslate.utils.logger.propagate = False
        argostranslate.utils.info = lambda *args: None
        argostranslate.utils.debug = lambda *args: None
    except Exception:
        pass

    for noisy_logger in ("argostranslate", "argostranslate.utils", "argostranslate.package", "urllib3"):
        log = logging.getLogger(noisy_logger)
        log.setLevel(logging.WARNING)
        log.propagate = False

    return log_file


def clear_log_file() -> bool:
    """
    Truncate and clear the active application log file(s).

    Purpose:
        Wipes active log contents (truncating app.log to 0 bytes) and removes
        any rotated backup logs (app.log.1, etc.). Flushes file handlers first.

    Returns:
        bool: True if cleared successfully, False otherwise.
    """
    try:
        root_logger = logging.getLogger()
        for handler in root_logger.handlers:
            if getattr(handler, "_readgoblin_handler", False) and hasattr(handler, "flush"):
                handler.flush()

        log_dir = get_log_dir()
        log_file = log_dir / "app.log"
        if log_file.exists():
            with open(log_file, "w", encoding="utf-8") as f:
                f.truncate(0)

        for backup in log_dir.glob("app.log.*"):
            try:
                backup.unlink(missing_ok=True)
            except Exception:
                pass
        return True
    except Exception as e:
        sys.stderr.write(f"Warning: Could not clear log file: {e}\n")
        return False


def install_exception_handler(show_dialog: bool = False) -> None:
    """
    Install a global exception hook to intercept unhandled crashes.

    Purpose:
        Captures top-level exceptions, writes full tracebacks to app.log,
        and presents a helpful native Qt dialog allowing users to copy error
        details or open the logs folder with one click.
    """
    old_hook = sys.excepthook

    def _global_excepthook(exc_type, exc_value, exc_traceback):
        # 1. Ignore KeyboardInterrupt and SystemExit
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            old_hook(exc_type, exc_value, exc_traceback)
            return

        # 2. Format and write full traceback to logger
        import traceback

        tb_lines = traceback.format_exception(exc_type, exc_value, exc_traceback)
        tb_text = "".join(tb_lines)
        logging.critical("Unhandled application exception:\n%s", tb_text)

        # 3. Present user-facing Qt dialog if enabled
        if show_dialog:
            try:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                from PySide6.QtWidgets import QApplication, QMessageBox

                app = QApplication.instance()
                if app is None:
                    app = QApplication([])

                log_file = get_log_dir() / "app.log"

                msg_box = QMessageBox()
                msg_box.setIcon(QMessageBox.Icon.Critical)
                msg_box.setWindowTitle("ReadGoblin — Unexpected Error")
                msg_box.setText(
                    "<h3>An unexpected error occurred</h3>"
                    "<p>ReadGoblin encountered an unhandled problem and needs to close.</p>"
                    f"<p>A diagnostic crash report has been saved to:<br><code>{log_file}</code></p>"
                )
                msg_box.setInformativeText(
                    "You can copy the error details or open the logs folder to submit a bug report."
                )
                msg_box.setDetailedText(tb_text)

                btn_open_folder = msg_box.addButton("Open Logs Folder", QMessageBox.ButtonRole.ActionRole)
                btn_copy = msg_box.addButton("Copy Error Details", QMessageBox.ButtonRole.ActionRole)
                btn_close = msg_box.addButton("Close", QMessageBox.ButtonRole.RejectRole)
                msg_box.setDefaultButton(btn_close)

                def _handle_clicked(button):
                    if button == btn_open_folder:
                        QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_log_dir())))
                    elif button == btn_copy:
                        clipboard = QApplication.clipboard()
                        if clipboard:
                            clipboard.setText(f"ReadGoblin Crash Report:\n\n{tb_text}")

                msg_box.buttonClicked.connect(_handle_clicked)
                msg_box.exec()
            except Exception as ui_err:
                logging.error("Failed to display crash dialog: %s", ui_err)
        old_hook(exc_type, exc_value, exc_traceback)

    sys.excepthook = _global_excepthook
