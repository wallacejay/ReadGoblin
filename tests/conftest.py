import pathlib
import pytest
from PySide6.QtCore import QSettings

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_processing_cache(tmp_path, monkeypatch):
    """The disk cache of each test lives in its own temporary folder, never in the user's data folder."""
    from readgoblin.app import processing_cache

    monkeypatch.setattr(processing_cache, "cache_folder", lambda: tmp_path / "rg_cache")
    monkeypatch.setattr(processing_cache, "_shared", None)
    yield


@pytest.fixture(autouse=True)
def isolated_app_data_dir(tmp_path, monkeypatch):
    """The app data folder (logs) of each test is temporary, so tests never touch or clear the user's real log."""
    app_data = tmp_path / "rg_app_data"
    monkeypatch.setenv("LOCALAPPDATA", str(app_data))
    monkeypatch.setenv("XDG_DATA_HOME", str(app_data))
    yield


@pytest.fixture(autouse=True)
def fresh_translation_download_manager():
    """Each test starts without a background translation-model download left by another test."""
    yield
    from readgoblin.ui.translation_download import _reset_translation_download_manager

    _reset_translation_download_manager()


@pytest.fixture(autouse=True)
def neutral_document_profile():
    """Each test starts with no open document's profile, so a Coordinator in one test never affects another."""
    from readgoblin.speech.sanitize.document_profile import NEUTRAL, set_document_profile

    set_document_profile(NEUTRAL)
    yield
    set_document_profile(NEUTRAL)


@pytest.fixture(autouse=True)
def guard_modal_dialogs(monkeypatch):
    """Ensure modal dialogs and message boxes never block headless test runs."""
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

    monkeypatch.setattr(QDialog, "exec", lambda self: 0)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: int(QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.No)
    monkeypatch.setattr(QMessageBox, "about", lambda *args, **kwargs: None)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: False)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: ("", ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: ("", ""))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args, **kwargs: "")
    # The export options dialog is accepted with its default (a single file), so exports run as before.
    from readgoblin.ui.export_dialog import ExportOptionsDialog

    monkeypatch.setattr(ExportOptionsDialog, "exec", lambda self: int(QDialog.DialogCode.Accepted))


@pytest.fixture(autouse=True)
def clean_test_preferences(tmp_path, monkeypatch):
    """Ensure test runs don't inherit or leak QSettings preferences across test cases or keys."""
    ini_path = str(tmp_path / "test_qsettings.ini")
    orig_init = QSettings.__init__

    def _isolated_qsettings_init(self, *args, **kwargs):
        is_readgoblin = False
        if not args and not kwargs:
            is_readgoblin = True
        elif any(isinstance(a, str) and "ReadGoblin" in a for a in args):
            is_readgoblin = True
        elif any(isinstance(v, str) and "ReadGoblin" in v for v in kwargs.values()):
            is_readgoblin = True

        if is_readgoblin:
            orig_init(self, ini_path, QSettings.Format.IniFormat)
        else:
            orig_init(self, *args, **kwargs)

    monkeypatch.setattr(QSettings, "__init__", _isolated_qsettings_init)
    yield


# Shared QApplication is provided natively by pytest-qt session fixture 'qapp'.


@pytest.fixture(scope="session")
def fixtures_path() -> pathlib.Path:
    """Path to the test fixtures directory."""
    return FIXTURES


@pytest.fixture(autouse=True)
def configure_testing_mode():
    """Ensure MainWindow defaults to testing_mode=True across unit and integration tests."""
    from readgoblin.ui.main_window import MainWindow

    prev_default = MainWindow.default_testing_mode
    MainWindow.default_testing_mode = True
    yield
    MainWindow.default_testing_mode = prev_default


@pytest.fixture(autouse=True)
def neutral_reading_options():
    """Every test starts from the neutral reading rules, whatever a MainWindow loaded before it."""
    from readgoblin.speech.reading_options import ReadingOptions, set_reading_options

    set_reading_options(ReadingOptions())
    yield
    set_reading_options(ReadingOptions())


@pytest.fixture(autouse=True)
def clear_sanitize_tts_cache():
    """Ensure sanitize_for_tts LRU cache is clean across test boundaries."""
    from readgoblin.speech.sanitize import sanitize_for_tts

    sanitize_for_tts.cache_clear()
    yield
    sanitize_for_tts.cache_clear()


@pytest.fixture
def make_mouse_event():
    """Factory helper creating standard Qt 6 6-argument QMouseEvent instances."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    def _factory(
        event_type,
        pos=QPointF(0, 0),
        global_pos=None,
        button=Qt.MouseButton.LeftButton,
        buttons=Qt.MouseButton.LeftButton,
        modifiers=Qt.KeyboardModifier.NoModifier,
    ):
        gpos = pos if global_pos is None else global_pos
        return QMouseEvent(event_type, pos, gpos, button, buttons, modifiers)

    return _factory


@pytest.fixture(autouse=True)
def isolated_voices_dir(request, tmp_path, monkeypatch):
    """Isolate voices directory to an empty temp dir by default; bypass with @pytest.mark.needs_voices."""
    if request.node.get_closest_marker("needs_voices"):
        yield
        return
    d = tmp_path / "voices"
    d.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("READGOBLIN_VOICES_DIR", str(d))
    yield


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    """Fail fast if a test tries to reach the network (tests must be offline)."""
    import socket
    real_connect = socket.socket.connect

    def guarded_connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise RuntimeError(f"Network access attempted in test: {address!r}")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


@pytest.fixture(autouse=True)
def pinned_system_language(monkeypatch):
    """Make defaults derived from the machine identical everywhere: an English system UI and no
    installed English -> language translation models. Tests that need otherwise patch these again."""
    monkeypatch.setattr("readgoblin.app.language_prefs._system_ui_languages", lambda: ["en-US"])
    monkeypatch.setattr("readgoblin.translation.argos_translator.installed_english_targets", lambda: [])
