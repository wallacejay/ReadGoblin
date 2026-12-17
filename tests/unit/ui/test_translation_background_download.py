"""Translation models keep downloading after the Translation Model Manager closes; installing is shown."""

import threading
import time

from PySide6.QtWidgets import QMessageBox

from readgoblin.ui.translation_download import get_translation_download_manager
from readgoblin.ui.translation_manager_dialog import (
    SUPPORTED_TRANSLATION_PAIRS,
    TranslationManagerDialog,
)

FAKE = "readgoblin.translation.argos_translator.download_and_install_translation_model"


def _wait(qapp, condition, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def _dialog(monkeypatch):
    monkeypatch.setattr("argostranslate.package.get_installed_packages", list)
    dlg = TranslationManagerDialog()
    pair = SUPPORTED_TRANSLATION_PAIRS[0]
    return dlg, (pair["from_code"], pair["to_code"])


class _Gate:
    """A fake download that reports progress, optionally starts installing, then waits to be released."""

    def __init__(self, install: bool = False):
        self.reached = threading.Event()
        self.release = threading.Event()
        self.install = install

    def __call__(self, from_code, to_code, status_callback=None, progress_callback=None, is_cancelled=None):
        progress_callback(40, "40 MB", "100 MB")
        if self.install:
            status_callback("Installing translation model...")
        self.reached.set()
        self.release.wait(5)
        return not (is_cancelled and is_cancelled())


def test_closing_the_window_lets_the_download_finish(qapp, monkeypatch):
    gate = _Gate()
    monkeypatch.setattr(FAKE, gate)
    dlg, key = _dialog(monkeypatch)
    results = []
    manager = get_translation_download_manager()
    manager.finished.connect(lambda f, t, ok, err: results.append((f, t, ok, err)))

    dlg._download_buttons[key].click()
    assert gate.reached.wait(3)
    dlg.close()
    assert manager.is_active()

    gate.release.set()
    assert _wait(qapp, lambda: not manager.is_active())
    assert results == [(key[0], key[1], True, "")]


def test_reopened_window_shows_the_running_download(qapp, monkeypatch):
    gate = _Gate()
    monkeypatch.setattr(FAKE, gate)
    dlg, key = _dialog(monkeypatch)
    dlg._download_buttons[key].click()
    assert gate.reached.wait(3)
    assert _wait(qapp, lambda: get_translation_download_manager().last_progress() is not None)
    dlg.close()

    again, _ = _dialog(monkeypatch)
    assert again.progress_container.isVisibleTo(again)
    assert again.progress_bar.value() == 40
    assert "40 MB of 100 MB" in again.lbl_progress_status.text()
    assert again._download_buttons[key].text() == "Cancel"
    assert again._download_buttons[key].isEnabled()
    gate.release.set()
    assert _wait(qapp, lambda: not get_translation_download_manager().is_active())
    assert not again.progress_container.isVisibleTo(again)
    again.close()


def test_installing_shows_an_animated_bar_and_cannot_be_cancelled(qapp, monkeypatch):
    gate = _Gate(install=True)
    monkeypatch.setattr(FAKE, gate)
    dlg, key = _dialog(monkeypatch)
    manager = get_translation_download_manager()
    dlg._download_buttons[key].click()
    assert gate.reached.wait(3)
    assert _wait(qapp, manager.is_installing)

    assert dlg.progress_bar.maximum() == 0  # busy animation instead of a frozen 100 %
    assert dlg.lbl_progress_status.text().startswith("Installing")
    button = dlg._download_buttons[key]
    assert button.text() == "Installing…" and not button.isEnabled()
    manager.cancel()
    assert not manager.worker._cancelled  # the install step is never cut
    gate.release.set()
    assert _wait(qapp, lambda: not manager.is_active())
    dlg.close()


def test_main_window_lcd_reports_a_model_installed_in_the_background(qapp, monkeypatch):
    from readgoblin.ui.main_window import MainWindow

    gate = _Gate()
    monkeypatch.setattr(FAKE, gate)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    win = MainWindow()
    updated = []
    monkeypatch.setattr(win.translation_ctl, "on_translation_models_updated", lambda: updated.append(True))
    manager = get_translation_download_manager()
    manager.start("en", "es", "English to Spanish")
    assert gate.reached.wait(3)
    gate.release.set()
    assert _wait(qapp, lambda: not manager.is_active())
    assert updated == [True]
    assert win.lbl_status.text() == "MODEL INSTALLED"
    win.close()


def test_failed_background_download_is_reported_on_the_lcd(qapp, monkeypatch):
    from readgoblin.ui.main_window import MainWindow

    def failing(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(FAKE, failing)
    win = MainWindow()
    manager = get_translation_download_manager()
    manager.start("en", "es", "English to Spanish")
    assert _wait(qapp, lambda: not manager.is_active())
    assert win.lbl_status.text() == "DOWNLOAD FAILED"
    win.close()
