"""
Unit tests verifying clean testing_mode dependency injection in MainWindow
and exception handler dialog controls without tight coupling to pytest runner state.
"""


from readgoblin.app.logging_config import install_exception_handler
from readgoblin.ui.main_window import MainWindow


def test_main_window_explicit_testing_mode_false(qapp):
    """Verify that MainWindow(testing_mode=False) explicitly reports False even within pytest."""
    win = MainWindow(testing_mode=False)
    try:
        assert win.is_testing_environment is False
        assert win.skip_first_run_check is False
        assert win.sync_load is False
    finally:
        win.close()


def test_main_window_explicit_testing_mode_true(qapp):
    """Verify that MainWindow(testing_mode=True) explicitly reports True."""
    win = MainWindow(testing_mode=True)
    try:
        assert win.is_testing_environment is True
        assert win.skip_first_run_check is True
        assert win.sync_load is True
    finally:
        win.close()


def test_main_window_testing_mode_setter(qapp):
    """Verify that is_testing_environment can be mutated explicitly via setter."""
    win = MainWindow(testing_mode=True)
    try:
        assert win.is_testing_environment is True
        win.is_testing_environment = False
        assert win.is_testing_environment is False
        assert win.skip_first_run_check is False
        assert win.sync_load is False
        win.is_testing_environment = True
        assert win.is_testing_environment is True
        assert win.skip_first_run_check is True
        assert win.sync_load is True
    finally:
        win.close()


def test_main_window_independent_injected_flags(qapp):
    """Verify skip_first_run_check and sync_load can be injected independently of testing_mode."""
    win = MainWindow(testing_mode=False, skip_first_run_check=True, sync_load=True)
    try:
        assert win.is_testing_environment is False
        assert win.skip_first_run_check is True
        assert win.sync_load is True
    finally:
        win.close()


def test_document_controller_respects_sync_load_flag(tmp_path):
    """Verify open_path honors sync parameter and window.sync_load cleanly."""
    txt_file = tmp_path / "test.txt"
    txt_file.write_text("Hello world test line", encoding="utf-8")

    # When sync_load=True on window, open_path executes synchronously without worker thread
    win_sync = MainWindow(sync_load=True)
    try:
        win_sync.open_path(str(txt_file))
        assert win_sync.coord.extracted is not None
        assert win_sync.document_ctl.load_worker is None
    finally:
        win_sync.close()


def test_install_exception_handler_custom_dialog_flag():
    """Verify install_exception_handler accepts explicit show_dialog flag."""
    import sys
    orig_hook = sys.excepthook
    try:
        install_exception_handler(show_dialog=False)
        assert sys.excepthook is not orig_hook
    finally:
        sys.excepthook = orig_hook


def test_production_entrypoints_pass_show_dialog_true():
    """Verify production entrypoints main() and run() explicitly pass show_dialog=True.

    This prevents silent crashes in production where users would otherwise miss the
    error dialog due to show_dialog defaulting to False for automated test suites.
    """
    import ast
    from pathlib import Path

    entrypoints = [
        (Path("src/readgoblin/main.py"), "main"),
        (Path("src/readgoblin/ui/main_window.py"), "run"),
    ]

    for file_path, func_name in entrypoints:
        assert file_path.is_file(), f"Entrypoint file {file_path} not found"
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        found = False
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == func_name:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        call_name = getattr(sub.func, "id", None)
                        if call_name == "install_exception_handler":
                            for kw in sub.keywords:
                                if kw.arg == "show_dialog" and getattr(kw.value, "value", None) is True:
                                    found = True
        assert found, f"{file_path}:{func_name}() must invoke install_exception_handler(show_dialog=True)"
