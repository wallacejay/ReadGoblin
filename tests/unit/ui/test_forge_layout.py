"""Forge window structure: header/controls decks, wordmark colors, role fonts."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame

from readgoblin.ui.controllers.mascot_controller import MASCOT_SIZE
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.theme_tokens import DARK, LIGHT


def _window(qtbot) -> MainWindow:
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    return w


def test_decks_exist_and_hold_the_expected_widgets(qtbot):
    w = _window(qtbot)
    assert isinstance(w.findChild(QFrame, "header_deck"), QFrame)
    assert isinstance(w.findChild(QFrame, "controls_deck"), QFrame)
    for name in ("lbl_mascot", "lbl_app_title", "btn_open", "lbl_name", "btn_clear_doc",
                 "lbl_status", "btn_menu", "btn_cancel_task"):
        assert w.header_deck.isAncestorOf(getattr(w, name)), name
    for name in ("seek", "lbl_seek", "vol_slider", "lang_combo", "voice_combo", "slider",
                 "transport_panel", "btn_prev", "btn_play_pause", "btn_stop", "btn_next"):
        assert w.controls_deck.isAncestorOf(getattr(w, name)), name


def test_transport_panel_has_no_shadow_effect(qtbot):
    w = _window(qtbot)
    assert w.transport_panel.graphicsEffect() is None
    assert not hasattr(w, "transport_shadow")


def test_theme_switch_updates_wordmark_colors(qtbot):
    w = _window(qtbot)
    w.theme_ctl.apply_theme(True)
    dark_html = w.lbl_app_title.text()
    assert DARK["brandText"] in dark_html and DARK["brandAccent"] in dark_html
    assert "READ" in dark_html and "GOBLIN" in dark_html
    w.theme_ctl.apply_theme(False)
    light_html = w.lbl_app_title.text()
    assert LIGHT["brandText"] in light_html and LIGHT["brandAccent"] in light_html


def test_mascot_is_36px_and_keeps_its_handlers(qtbot):
    w = _window(qtbot)
    pm = w.lbl_mascot.pixmap()
    if not pm.isNull():
        assert max(pm.width(), pm.height()) <= MASCOT_SIZE * pm.devicePixelRatio()
        assert MASCOT_SIZE == 36
    assert w.lbl_mascot.mousePressEvent == w.mascot_ctl.on_mascot_pressed
    assert w.lbl_app_title.mousePressEvent == w.mascot_ctl.on_title_pressed


def test_reading_font_is_literata_and_survives_theme_switch(qtbot):
    w = _window(qtbot)
    w.preview.set_font_size(20)
    w.theme_ctl.apply_theme(not w.theme_ctl.is_dark)
    font = w.preview.original_edit.font()
    assert font.family() == "Literata"
    assert font.pointSize() == 20
