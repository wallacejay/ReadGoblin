"""Tests for the secondary-language selector of the first-run setup dialog."""

from __future__ import annotations

import pytest

from readgoblin.app import language_prefs as prefs
from readgoblin.app.settings import app_settings
from readgoblin.ui.first_run_setup_dialog import FirstRunSetupDialog


@pytest.fixture(autouse=True)
def _nothing_installed(monkeypatch):
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: False)
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: False)
    # A Spanish system makes Spanish the default selection, which most of these tests start from.
    monkeypatch.setattr(prefs, "_system_ui_languages", lambda: ["es-MX", "es"])
    app_settings().remove(prefs.SECONDARY_LANGUAGE_KEY)
    yield
    app_settings().remove(prefs.SECONDARY_LANGUAGE_KEY)


def _select(dlg, code):
    dlg.cmb_secondary.setCurrentIndex(0 if code is None else dlg.cmb_secondary.findData(code))


def test_selector_offers_none_and_the_registered_secondary_languages(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    from readgoblin.text.languages import secondary_language_choices

    expected = [None] + [lang.code for lang in secondary_language_choices("en")]
    assert [dlg.cmb_secondary.itemData(i) for i in range(dlg.cmb_secondary.count())] == expected
    assert expected[1] == "es"  # registry order: Spanish is listed first
    assert dlg.cmb_secondary.itemText(0).startswith("None")
    assert dlg.cmb_secondary.itemText(1) == "Spanish"


def test_a_spanish_system_preselects_spanish(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    assert dlg.cmb_secondary.currentData() == "es"
    assert all(not w.isHidden() for w in dlg._language_rows["es"])
    assert not dlg._lbl_translation_header.isHidden()
    assert dlg.chk_es_voice.isChecked() and dlg.chk_trans_en_es.isChecked() and dlg.chk_trans_es_en.isChecked()


def test_an_english_system_preselects_no_secondary_language(qtbot, monkeypatch):
    monkeypatch.setattr(prefs, "_system_ui_languages", lambda: ["en-US"])
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    assert dlg.cmb_secondary.currentData() is None
    assert all(w.isHidden() for w in dlg._language_rows["es"])
    assert dlg._lbl_translation_header.isHidden()


def test_stored_none_preselects_none_and_hides_the_secondary_rows(qtbot):
    prefs.set_secondary_language(None)
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    assert dlg.cmb_secondary.currentData() is None
    assert all(w.isHidden() for w in dlg._language_rows["es"])
    assert dlg._lbl_translation_header.isHidden()
    assert not dlg.chk_en_voice.isHidden()


def test_choosing_none_leaves_only_the_english_voice_in_the_queue(qtbot, monkeypatch):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, None)
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert [item["name"] for item in dlg._download_queue] == ["Voice EN (LJSpeech Medium)"]


def test_choosing_spanish_queues_both_voices_and_both_pairs(qtbot, monkeypatch):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert len(dlg._download_queue) == 4


def test_all_english_installed_with_none_disables_install(qtbot, monkeypatch):
    monkeypatch.setattr(FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: vid == "en_US-ljspeech-medium")
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    assert dlg.btn_install.isEnabled()  # Spanish pieces are still missing
    _select(dlg, None)
    assert not dlg.btn_install.isEnabled()
    assert "already installed" in dlg.lbl_status.text()
    _select(dlg, "es")
    assert dlg.btn_install.isEnabled()


def test_the_choice_is_saved_only_when_the_user_changed_it(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    dlg._on_skip_clicked()
    assert app_settings().value(prefs.SECONDARY_LANGUAGE_KEY, None) is None

    dlg2 = FirstRunSetupDialog()
    qtbot.addWidget(dlg2)
    _select(dlg2, None)
    dlg2._on_skip_clicked()
    assert prefs.get_secondary_language() is None
    assert app_settings().value(prefs.SECONDARY_LANGUAGE_KEY) == "none"


def test_selector_is_locked_while_downloading_and_unlocked_on_cancel(qtbot, monkeypatch):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert not dlg.cmb_secondary.isEnabled()
    dlg._cancel_current_download()
    assert dlg.cmb_secondary.isEnabled()


def test_french_rows_are_built_from_the_registry_and_hidden_for_spanish(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    assert dlg.chk_fr_voice.text().startswith("Voice FR: Tom Medium")
    assert dlg.chk_trans_en_fr.text().startswith("EN → FR: English to French")
    assert dlg.chk_trans_fr_en.text().startswith("FR → EN: French to English")
    assert all(w.isHidden() for w in dlg._language_rows["fr"])  # Spanish is the default on a Spanish system
    assert not dlg._lbl_translation_header.isHidden()


def test_choosing_french_shows_only_the_french_rows(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, "fr")
    assert all(not w.isHidden() for w in dlg._language_rows["fr"])
    assert all(w.isHidden() for w in dlg._language_rows["es"])
    assert not dlg._lbl_translation_header.isHidden()
    _select(dlg, None)
    assert all(w.isHidden() for w in dlg._language_rows["fr"])
    assert dlg._lbl_translation_header.isHidden()


def test_choosing_french_queues_the_english_voice_the_french_voice_and_both_pairs(qtbot, monkeypatch):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, "fr")
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert [item["name"] for item in dlg._download_queue] == [
        "Voice EN (LJSpeech Medium)",
        "Voice FR (Tom Medium)",
        "Translation model (EN → FR)",
        "Translation model (FR → EN)",
    ]
    assert dlg._download_queue[1]["voice"].id == "fr_FR-tom-medium"
    assert (dlg._download_queue[2]["from_code"], dlg._download_queue[2]["to_code"]) == ("en", "fr")


def test_french_rows_already_installed_are_locked_and_skipped(qtbot, monkeypatch):
    monkeypatch.setattr(
        FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: vid in ("en_US-ljspeech-medium", "fr_FR-tom-medium")
    )
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: (f, t) == ("en", "fr"))
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, "fr")
    assert not dlg.chk_fr_voice.isEnabled() and not dlg.chk_trans_en_fr.isEnabled()
    assert dlg.chk_trans_fr_en.isEnabled()
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert [item["name"] for item in dlg._download_queue] == ["Translation model (FR → EN)"]


def test_french_voice_checkbox_carries_the_license_notice(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    tip = dlg.chk_fr_voice.toolTip()
    assert "AGPLv3" in tip and "base voice not identified" in tip


def test_french_rows_are_locked_while_downloading(qtbot, monkeypatch):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, "fr")
    monkeypatch.setattr(FirstRunSetupDialog, "_process_next_in_queue", lambda self: None)
    dlg._start_download_queue()
    assert not dlg.chk_fr_voice.isEnabled()
    assert not dlg.chk_trans_en_fr.isEnabled() and not dlg.chk_trans_fr_en.isEnabled()


def test_every_language_including_spanish_gets_its_rows_from_the_registry(qtbot):
    from readgoblin.text.languages import LANGUAGES, secondary_language_choices

    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    for lang in [LANGUAGES["en"], *secondary_language_choices("en")]:
        voice_chk = getattr(dlg, f"chk_{lang.code}_voice")
        assert voice_chk.text().startswith(f"Voice {lang.code.upper()}: {lang.starter_voice_label}")
        assert voice_chk in [item["chk"] for item in dlg._language_items[lang.code]]
    for lang in secondary_language_choices("en"):
        assert getattr(dlg, f"chk_trans_en_{lang.code}").text().startswith(f"EN → {lang.code.upper()}")
        assert getattr(dlg, f"chk_trans_{lang.code}_en").text().startswith(f"{lang.code.upper()} → EN")


def test_english_rows_stay_visible_whatever_the_secondary_language(qtbot):
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    for code in (None, "es", "fr", "pt"):
        _select(dlg, code)
        assert all(not w.isHidden() for w in dlg._language_rows["en"])



def test_installing_a_translation_model_shows_an_animated_bar_and_locks_cancel(qtbot, monkeypatch):
    import threading

    from PySide6.QtWidgets import QProgressBar

    release = threading.Event()

    def fake(from_code, to_code, status_callback=None, progress_callback=None, is_cancelled=None):
        progress_callback(100, "88 MB", "88 MB")
        status_callback("Installing translation model...")
        release.wait(5)
        return True

    monkeypatch.setattr("readgoblin.translation.argos_translator.download_and_install_translation_model", fake)
    monkeypatch.setattr(
        FirstRunSetupDialog, "_is_voice_installed", lambda self, vid: vid in ("en_US-ljspeech-medium", "fr_FR-tom-medium")
    )
    monkeypatch.setattr(FirstRunSetupDialog, "_is_translation_installed", lambda self, f, t: (f, t) == ("en", "fr"))
    dlg = FirstRunSetupDialog()
    qtbot.addWidget(dlg)
    _select(dlg, "fr")
    dlg._start_download_queue()  # only FR -> EN is left to install
    qtbot.waitUntil(lambda: dlg.lbl_status.text().startswith("Installing"), timeout=3000)

    assert not dlg.btn_skip.isEnabled()
    assert "cannot be interrupted" in dlg.btn_skip.toolTip()
    busy = [bar for bar in dlg.findChildren(QProgressBar) if bar.isVisibleTo(dlg) and bar.maximum() == 0]
    assert busy  # an animated bar instead of a bar frozen at 100 %
    release.set()
    qtbot.waitUntil(dlg.btn_skip.isEnabled, timeout=5000)
