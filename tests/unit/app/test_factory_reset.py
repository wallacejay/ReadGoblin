"""Restore Factory Defaults: logic (app.factory_reset) and the Settings > Storage flow."""

import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from PySide6.QtWidgets import QDialog, QMessageBox

from readgoblin.app import factory_reset as fr
from readgoblin.app.paths import voices_dir
from readgoblin.app.settings import app_settings


def _voice(folder: Path, voice_id: str, size: int = 1000) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{voice_id}.onnx").write_bytes(b"x" * size)
    (folder / f"{voice_id}.onnx.json").write_text("{}", encoding="utf-8")


@pytest.fixture
def fake_argos(monkeypatch, tmp_path):
    """Two installed translation packages whose files live in a temporary packages folder."""
    pkg_dir = tmp_path / "argos_packages"
    packages = []
    for src, tgt in (("en", "it"), ("en", "fr")):
        folder = pkg_dir / f"translate-{src}_{tgt}"
        folder.mkdir(parents=True)
        (folder / "model.bin").write_bytes(b"m" * 500)
        packages.append(SimpleNamespace(from_code=src, to_code=tgt, package_path=folder))

    def uninstall(package):
        for f in package.package_path.iterdir():
            f.unlink()
        package.package_path.rmdir()
        packages.remove(package)

    fake_package = ModuleType("argostranslate.package")
    fake_package.get_installed_packages = lambda: list(packages)
    fake_package.uninstall = uninstall
    fake_root = ModuleType("argostranslate")
    fake_root.package = fake_package
    monkeypatch.setitem(sys.modules, "argostranslate", fake_root)
    monkeypatch.setitem(sys.modules, "argostranslate.package", fake_package)
    monkeypatch.setattr("readgoblin.translation.argos_translator.reset_translation_cache", lambda: None)
    monkeypatch.setenv("ARGOS_PACKAGES_DIR", str(pkg_dir))
    return packages


def test_nothing_selected_changes_nothing():
    app_settings().setValue("preferences/speed", 7)
    _voice(voices_dir(), "es_ES-sample-medium")
    report = fr.factory_reset(fr.ResetOptions())
    assert report.freed_bytes == 0
    assert app_settings().value("preferences/speed") is not None
    assert (voices_dir() / "es_ES-sample-medium.onnx").is_file()


def test_settings_reset_keeps_recent_files_unless_selected():
    settings = app_settings()
    settings.setValue("preferences/speed", 7)
    settings.setValue(fr.RECENT_FILES_KEY, ["a.pdf", "b.pdf"])
    fr.factory_reset(fr.ResetOptions(settings=True))
    settings = app_settings()
    assert settings.value("preferences/speed") is None
    assert settings.value(fr.RECENT_FILES_KEY) == ["a.pdf", "b.pdf"]

    fr.factory_reset(fr.ResetOptions(settings=True, recent_files=True))
    assert app_settings().value(fr.RECENT_FILES_KEY) is None


def test_recent_files_alone_keeps_other_settings():
    settings = app_settings()
    settings.setValue("preferences/speed", 7)
    settings.setValue(fr.RECENT_FILES_KEY, ["a.pdf"])
    fr.factory_reset(fr.ResetOptions(recent_files=True))
    assert app_settings().value(fr.RECENT_FILES_KEY) is None
    assert int(app_settings().value("preferences/speed")) == 7


def test_voice_reset_keeps_starter_voice_and_reports_freed_bytes():
    folder = voices_dir()
    _voice(folder, "en_US-ljspeech-medium", 3000)
    _voice(folder, "it_IT-sample-medium", 2000)
    _voice(folder / "provider", "fr_FR-sample-low", 1000)
    (folder / "it_IT-sample-medium.tokens.txt").write_text("a 1", encoding="utf-8")
    (folder / "notes.md").write_text("keep", encoding="utf-8")
    expected = fr.voices_size()

    report = fr.factory_reset(fr.ResetOptions(voices=True))

    assert report.freed_bytes == expected > 0
    assert not report.failed
    assert (folder / "en_US-ljspeech-medium.onnx").is_file()
    assert (folder / "en_US-ljspeech-medium.onnx.json").is_file()
    assert not (folder / "it_IT-sample-medium.onnx").exists()
    assert not (folder / "it_IT-sample-medium.tokens.txt").exists()
    assert not (folder / "provider" / "fr_FR-sample-low.onnx").exists()
    assert (folder / "notes.md").is_file()


def test_voice_that_cannot_be_deleted_is_reported(monkeypatch):
    _voice(voices_dir(), "de_DE-sample-medium")
    original_unlink = Path.unlink

    def locked(self, *args, **kwargs):
        if self.suffix == ".onnx":
            raise PermissionError("in use")
        return original_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", locked)
    report = fr.factory_reset(fr.ResetOptions(voices=True))
    assert report.failed == ["de_DE-sample-medium.onnx"]


def test_translation_models_are_uninstalled(fake_argos):
    assert fr.translation_models_size() == 1000
    report = fr.factory_reset(fr.ResetOptions(translation_models=True))
    assert fake_argos == []
    assert report.freed_bytes == 1000


def test_cache_reset_empties_the_cache():
    from readgoblin.app.processing_cache import shared_cache

    shared_cache().put("k", "texto " * 200)
    assert fr.cache_size() > 0
    fr.factory_reset(fr.ResetOptions(cache=True))
    assert shared_cache().get("k") is None


# --- Dialog and Settings flow ---------------------------------------------------------------------------


def test_dialog_defaults_and_reset_button(qapp):
    from readgoblin.ui.factory_reset_dialog import FactoryResetDialog

    dlg = FactoryResetDialog()
    opts = dlg.options()
    assert (opts.settings, opts.recent_files, opts.cache) == (True, True, True)
    assert (opts.voices, opts.translation_models) == (False, False)
    assert "cannot be undone" in dlg.lbl_summary.text()
    assert "close" in dlg.lbl_summary.text()
    for chk in (dlg.chk_settings, dlg.chk_recent, dlg.chk_cache):
        chk.setChecked(False)
    assert not dlg.btn_reset.isEnabled()
    dlg.chk_voices.setChecked(True)
    assert dlg.btn_reset.isEnabled()
    assert "downloaded again" in dlg.lbl_summary.text()


def _settings_dialog(qapp, monkeypatch, options):
    from readgoblin.ui import factory_reset_dialog
    from readgoblin.ui.main_window import MainWindow
    from readgoblin.ui.settings_dialog import SettingsDialog

    monkeypatch.setattr(factory_reset_dialog.FactoryResetDialog, "exec", lambda self: int(QDialog.DialogCode.Accepted))
    monkeypatch.setattr(factory_reset_dialog.FactoryResetDialog, "options", lambda self: options)
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: messages.append(a[2]) or QMessageBox.StandardButton.Ok)
    win = MainWindow()
    return win, SettingsDialog(win), messages


def test_settings_reset_closes_without_saving_preferences(qapp, monkeypatch):
    win, dlg, messages = _settings_dialog(qapp, monkeypatch, fr.ResetOptions(settings=True))
    win.show()
    win.slider.setValue(win.slider.maximum())
    dlg._restore_factory_defaults()
    assert "close now" in messages[-1]
    assert win._skip_save_preferences is True
    assert not win.isVisible()
    assert app_settings().value("preferences/speed") is None


def test_partial_reset_refreshes_in_place(qapp, monkeypatch):
    app_settings().setValue(fr.RECENT_FILES_KEY, ["a.pdf"])
    _voice(voices_dir(), "pt_PT-sample-medium")
    win, dlg, messages = _settings_dialog(qapp, monkeypatch, fr.ResetOptions(recent_files=True, voices=True))
    refreshed = []
    monkeypatch.setattr(win, "_refresh_voices", lambda: refreshed.append(True))
    dlg._restore_factory_defaults()
    assert refreshed == [True]
    assert "Freed" in messages[-1]
    assert not (voices_dir() / "pt_PT-sample-medium.onnx").exists()
    assert app_settings().value(fr.RECENT_FILES_KEY) is None
    assert not getattr(win, "_skip_save_preferences", False)
    win.close()


def test_reset_refused_while_exporting(qapp, monkeypatch):
    win, dlg, messages = _settings_dialog(qapp, monkeypatch, fr.ResetOptions(cache=True))
    win.export_worker = object()
    called = []
    monkeypatch.setattr(fr, "factory_reset", lambda *a, **k: called.append(True))
    dlg._restore_factory_defaults()
    assert called == []
    assert "audio export" in messages[-1]
    win.export_worker = None
    win.close()


def test_recent_files_reset_also_clears_the_log():
    from readgoblin.app.logging_config import get_log_dir

    log_file = get_log_dir() / "app.log"
    log_file.write_text("opened some document\n", encoding="utf-8")
    fr.factory_reset(fr.ResetOptions(cache=True))
    assert log_file.read_text(encoding="utf-8") != ""
    fr.factory_reset(fr.ResetOptions(recent_files=True))
    assert log_file.read_text(encoding="utf-8") == ""


def test_settings_reset_shows_the_setup_once_even_with_voices(qapp, monkeypatch):
    from readgoblin.ui import first_run_setup_dialog
    from readgoblin.ui.main_window import MainWindow

    from readgoblin.speech import voices as voices_mod
    from readgoblin.speech.base import Voice

    starter = Voice(id="en_US-ljspeech-medium", name="LJSpeech", language="en", engine="piper", available=True)
    monkeypatch.setattr(voices_mod, "scan_piper_dir", lambda d: [starter])
    monkeypatch.setattr(voices_mod, "scan_onnx_dir", lambda d: [])
    shown = []
    monkeypatch.setattr(first_run_setup_dialog.FirstRunSetupDialog, "exec", lambda self: shown.append(True) or 0)
    win = MainWindow(skip_first_run_check=False)

    win._check_first_run_setup()
    assert shown == []  # a voice is installed and nothing was reset

    fr.factory_reset(fr.ResetOptions(settings=True))
    win._check_first_run_setup()
    assert shown == [True]
    win._check_first_run_setup()
    assert shown == [True]  # only once
    win.close()


def test_resets_without_settings_do_not_bring_the_setup_back():
    fr.factory_reset(fr.ResetOptions(recent_files=True, cache=True))
    assert app_settings().value(fr.SHOW_SETUP_KEY) is None
