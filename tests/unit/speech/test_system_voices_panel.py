"""Tests for the "System voices" panel of the Voice Manager dialog."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QPushButton

from readgoblin.speech import system_voices as sv
from readgoblin.speech.base import Voice
from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog


def _v(vid: str, lang: str, engine: str = "pyttsx3") -> Voice:
    return Voice(id=vid, name=vid, language=lang, engine=engine, available=True)


def _dialog(tmp_path, monkeypatch, inventory, others=()):
    monkeypatch.setattr(VoiceManagerDialog, "_system_voice_inventory", lambda self: list(inventory))
    monkeypatch.setattr(VoiceManagerDialog, "_other_available_voices", lambda self: list(others))
    monkeypatch.setattr(VoiceManagerDialog, "_is_voice_in_use", lambda self, voice_id: (False, ""))
    sv.reset_system_voice_switches()
    dlg = VoiceManagerDialog(voices_dir=tmp_path)
    emitted: list[int] = []
    dlg.voices_updated.connect(lambda: emitted.append(1))
    return dlg, emitted


def _pill(dlg, code):
    return dlg.system_panel.findChild(QPushButton, f"system_voices_lang_{code}")


def _answer(monkeypatch, button):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: button)


def test_panel_lists_one_pill_per_installed_language_with_counts(qapp, tmp_path, monkeypatch):
    dlg, _ = _dialog(tmp_path, monkeypatch, [_v("a", "en"), _v("b", "fr"), _v("c", "fr")])
    assert "Connected" in dlg.btn_system_master.text()
    assert "English (1)" in _pill(dlg, "en").text()
    assert "French (2)" in _pill(dlg, "fr").text()  # registered languages show their name
    assert _pill(dlg, "de") is None
    dlg.close()


def test_panel_with_no_system_voices_says_so(qapp, tmp_path, monkeypatch):
    dlg, _ = _dialog(tmp_path, monkeypatch, [])
    assert "No system voices" in dlg.lbl_system_hint.text()
    dlg.close()


def test_system_provider_is_not_a_row_of_the_providers_table(qapp, tmp_path, monkeypatch):
    dlg, _ = _dialog(tmp_path, monkeypatch, [_v("a", "en")])
    names = [dlg.providers_table.item(r, 0).text() for r in range(dlg.providers_table.rowCount())]
    assert not any("System" in n for n in names)
    dlg.close()


def test_language_switch_hides_only_that_language_and_notifies(qapp, tmp_path, monkeypatch):
    others = [_v("p_en", "en", "piper"), _v("p_fr", "fr", "piper")]
    dlg, emitted = _dialog(tmp_path, monkeypatch, [_v("a", "en"), _v("b", "fr")], others)
    _pill(dlg, "fr").click()
    assert sv.is_language_enabled("fr") is False
    assert sv.is_language_enabled("en") is True
    assert "Disconnected" not in dlg.btn_system_master.text()
    assert _pill(dlg, "fr").text().startswith("⚪")
    assert _pill(dlg, "en").text().startswith("🟢")
    assert emitted == [1]
    _pill(dlg, "fr").click()  # and back on
    assert sv.is_language_enabled("fr") is True
    assert emitted == [1, 1]
    dlg.close()


def test_master_switch_disables_the_language_pills(qapp, tmp_path, monkeypatch):
    others = [_v("p_en", "en", "piper")]
    dlg, emitted = _dialog(tmp_path, monkeypatch, [_v("a", "en")], others)
    dlg.btn_system_master.click()
    assert sv.is_system_provider_enabled() is False
    assert "Disconnected" in dlg.btn_system_master.text()
    assert _pill(dlg, "en").isEnabled() is False
    assert emitted == [1]
    dlg.btn_system_master.click()
    assert sv.is_system_provider_enabled() is True
    assert _pill(dlg, "en").isEnabled() is True
    dlg.close()


def test_disconnecting_the_last_voice_of_a_language_needs_confirmation(qapp, tmp_path, monkeypatch):
    dlg, emitted = _dialog(tmp_path, monkeypatch, [_v("a", "fr")], others=[])
    _answer(monkeypatch, QMessageBox.StandardButton.No)
    _pill(dlg, "fr").click()
    assert sv.is_language_enabled("fr") is True  # declined: nothing changes
    assert emitted == []

    _answer(monkeypatch, QMessageBox.StandardButton.Yes)
    _pill(dlg, "fr").click()
    assert sv.is_language_enabled("fr") is False
    assert emitted == [1]
    dlg.close()


def test_master_switch_also_asks_before_removing_the_last_voices(qapp, tmp_path, monkeypatch):
    dlg, _ = _dialog(tmp_path, monkeypatch, [_v("a", "en"), _v("b", "fr")], others=[_v("p", "en", "piper")])
    _answer(monkeypatch, QMessageBox.StandardButton.No)
    dlg.btn_system_master.click()
    assert sv.is_system_provider_enabled() is True  # French would be left without a voice
    _answer(monkeypatch, QMessageBox.StandardButton.Yes)
    dlg.btn_system_master.click()
    assert sv.is_system_provider_enabled() is False
    dlg.close()


def test_a_voice_in_use_blocks_the_switch(qapp, tmp_path, monkeypatch):
    others = [_v("p_en", "en", "piper"), _v("p_fr", "fr", "piper")]
    dlg, emitted = _dialog(tmp_path, monkeypatch, [_v("a", "fr")], others)
    shown: list[str] = []
    monkeypatch.setattr(VoiceManagerDialog, "_is_voice_in_use", lambda self, voice_id: (True, "In use."))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    _pill(dlg, "fr").click()
    assert sv.is_language_enabled("fr") is True
    assert emitted == []
    assert shown and "In use." in shown[0]
    dlg.btn_system_master.click()
    assert sv.is_system_provider_enabled() is True
    dlg.close()


def test_restore_all_defaults_reconnects_system_voices(qapp, tmp_path, monkeypatch):
    others = [_v("p_en", "en", "piper")]
    dlg, _ = _dialog(tmp_path, monkeypatch, [_v("a", "en")], others)
    sv.set_system_provider_enabled(False)
    sv.set_language_enabled("en", False)
    dlg._populate_system_voices_panel()
    assert "Disconnected" in dlg.btn_system_master.text()

    _answer(monkeypatch, QMessageBox.StandardButton.Yes)
    dlg._on_restore_all_defaults()
    assert sv.is_system_provider_enabled() is True
    assert sv.get_disabled_languages() == set()
    assert "Connected" in dlg.btn_system_master.text()
    assert _pill(dlg, "en").text().startswith("🟢")
    dlg.close()
