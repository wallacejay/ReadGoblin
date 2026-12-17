"""
Main entry point for launching the ReadGoblin application.
"""

from __future__ import annotations

import os
import pathlib
import sys


def _prepare_portable_environment(exe_p: pathlib.Path) -> None:
    """Configure writable directories, QSettings, Argos and voices isolation for frozen portable mode."""
    # 1. Unextracted ZIP check: verify sibling folders exist
    if not (exe_p / "_internal").is_dir():
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(
                    0,
                    "ReadGoblin must be extracted before running.\n\n"
                    "Please extract the entire contents of the ZIP archive into a folder "
                    "and launch ReadGoblin.exe from the extracted folder.",
                    "ReadGoblin — Extraction Required",
                    0x10 | 0x0,  # MB_ICONERROR | MB_OK
                )
            except Exception:
                pass
        sys.exit(1)

    # 2. Check writeability for true portable mode vs read-only media fallback
    is_writable = False
    try:
        test_f = exe_p / ".write_test"
        test_f.touch()
        test_f.unlink(missing_ok=True)
        is_writable = True
    except Exception:
        is_writable = False

    if is_writable:
        data_dir = exe_p / "data"
        logs_dir = exe_p / "logs"
        voices_dir = exe_p / "voices"
    else:
        from readgoblin.app.logging_config import get_app_data_dir

        app_data = get_app_data_dir()
        data_dir = app_data / "data"
        logs_dir = app_data / "logs"
        voices_dir = app_data / "voices"

    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    voices_dir.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("READGOBLIN_VOICES_DIR", str(voices_dir))

    # 3. QSettings isolation: redirect all QSettings to local data/config.ini
    try:
        from PySide6.QtCore import QSettings

        ini_file = str((data_dir / "config.ini").resolve())
        _orig_qsettings_init = QSettings.__init__

        def _portable_qsettings_init(self, *args, **kwargs):
            if (len(args) == 2 and args[0] == "ReadGoblin" and args[1] == "ReadGoblin") or (not args and not kwargs):
                _orig_qsettings_init(self, ini_file, QSettings.Format.IniFormat)
            else:
                _orig_qsettings_init(self, *args, **kwargs)

        QSettings.__init__ = _portable_qsettings_init
    except Exception:
        pass

    # 4. Argos Translate isolation
    portable_argos = data_dir / "argos-translate"
    portable_argos.mkdir(parents=True, exist_ok=True)
    os.environ["ARGOS_PACKAGES_DIR"] = str(portable_argos / "packages")
    os.environ["XDG_DATA_HOME"] = str(portable_argos / "share")
    os.environ["XDG_CACHE_HOME"] = str(portable_argos / "cache")

    # 5. Cleanup stale partial downloads from previous interrupted sessions
    for cleanup_dir in (voices_dir, portable_argos / "cache" / "downloads"):
        if cleanup_dir.is_dir():
            for stale in cleanup_dir.glob("*.tmp"):
                try:
                    stale.unlink(missing_ok=True)
                except Exception:
                    pass
            for stale in cleanup_dir.glob("*.part"):
                try:
                    stale.unlink(missing_ok=True)
                except Exception:
                    pass


def main() -> None:
    """
    Launch the ReadGoblin desktop GUI and exit with its return code.

    Purpose:
        Acts as the primary executable entry point for console scripts and direct invocation.

    Usage:
        python -m readgoblin.main
    """
    os.environ.setdefault("ARGOS_CHUNK_TYPE", "MINISBD")
    os.environ.setdefault("ARGOS_COMPUTE_TYPE", "default")

    if getattr(sys, "frozen", False):
        exe_p = pathlib.Path(sys.executable).resolve().parent
        _prepare_portable_environment(exe_p)

    if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
        search_bases: list[pathlib.Path] = []
        if hasattr(sys, "_MEIPASS"):
            search_bases.append(pathlib.Path(sys._MEIPASS))
        if getattr(sys, "frozen", False):
            exe_p = pathlib.Path(sys.executable).resolve().parent
            search_bases.extend([exe_p, exe_p / "_internal"])
        else:
            try:
                import importlib.util

                for pkg in ("onnxruntime", "ctranslate2", "sherpa_onnx"):
                    spec = importlib.util.find_spec(pkg)
                    if spec and spec.origin:
                        search_bases.append(pathlib.Path(spec.origin).parent)
            except Exception:
                pass

        for base in search_bases:
            for sub in ("capi", "onnxruntime/capi", "ctranslate2", "sherpa_onnx/lib", "lib", "."):
                d = (base / sub).resolve()
                if d.is_dir():
                    try:
                        os.add_dll_directory(str(d))
                    except Exception:
                        pass

    from readgoblin.app.logging_config import install_exception_handler, setup_logging
    from readgoblin.ui.main_window import run

    setup_logging()
    install_exception_handler(show_dialog=True)
    sys.exit(run())


if __name__ == "__main__":
    main()
