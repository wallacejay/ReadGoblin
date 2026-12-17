"""The Translation Model Manager can cancel a running download and never stays locked."""

import threading
import time

from PySide6.QtWidgets import QMessageBox

from readgoblin.ui.translation_manager_dialog import SUPPORTED_TRANSLATION_PAIRS, TranslationManagerDialog


def _wait(qapp, condition, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def _dialog(monkeypatch):
    monkeypatch.setattr("argostranslate.package.get_installed_packages", lambda: [])
    dlg = TranslationManagerDialog()
    pair = SUPPORTED_TRANSLATION_PAIRS[0]
    return dlg, (pair["from_code"], pair["to_code"])


def test_download_button_becomes_cancel_and_restores_after_cancel(qapp, monkeypatch):
    started = threading.Event()

    def fake_download(from_code, to_code, status_callback=None, progress_callback=None, is_cancelled=None):
        started.set()
        while not is_cancelled():
            time.sleep(0.01)
        return False

    monkeypatch.setattr("readgoblin.translation.argos_translator.download_and_install_translation_model", fake_download)
    dlg, key = _dialog(monkeypatch)
    button = dlg._download_buttons[key]
    assert button.text() == "Download"

    button.click()
    assert button.text() == "Cancel" and button.isEnabled()
    assert started.wait(3)

    button.click()  # Cancel
    assert _wait(qapp, lambda: dlg._active_worker is None)
    assert not dlg.progress_container.isVisibleTo(dlg)
    restored = dlg._download_buttons[key]
    assert restored.text() == "Download" and restored.isEnabled()
    dlg.close()


def test_failed_download_unlocks_the_dialog(qapp, monkeypatch):
    def failing(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr("readgoblin.translation.argos_translator.download_and_install_translation_model", failing)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    dlg, key = _dialog(monkeypatch)

    dlg._download_buttons[key].click()
    assert _wait(qapp, lambda: dlg._active_worker is None)
    assert dlg._download_buttons[key].text() == "Download"
    assert dlg._download_buttons[key].isEnabled()
    dlg.close()


def test_other_rows_are_locked_while_downloading(qapp, monkeypatch):
    release = threading.Event()

    def slow(from_code, to_code, status_callback=None, progress_callback=None, is_cancelled=None):
        release.wait(5)
        return False

    monkeypatch.setattr("readgoblin.translation.argos_translator.download_and_install_translation_model", slow)
    dlg, key = _dialog(monkeypatch)
    others = [b for k, b in dlg._download_buttons.items() if k != key]

    dlg._download_buttons[key].click()
    assert all(not b.isEnabled() for b in others)
    dlg._download_buttons[key].click()  # Cancel
    release.set()
    assert _wait(qapp, lambda: dlg._active_worker is None)
    dlg.close()
