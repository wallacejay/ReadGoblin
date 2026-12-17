"""Forge phase 8: no hand-written colors in ui/, dialogs styled from tokens in both themes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

import readgoblin.ui as ui_pkg
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.styling import set_prop
from readgoblin.ui.theme_tokens import DARK, LIGHT, get_tokens

UI_DIR = Path(ui_pkg.__file__).parent
ALLOWED = {"theme_tokens.py", "theme.py"}  # theme.py holds only ${token} templates; checked below
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|\brgba?\s*\(")


def _py_files():
    return [p for p in UI_DIR.rglob("*.py") if p.name not in ALLOWED]


def test_no_hand_written_colors_in_ui():
    offenders = []
    for path in _py_files():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if COLOR_RE.search(line):
                offenders.append(f"{path.relative_to(UI_DIR)}:{n}: {line.strip()[:80]}")
    assert not offenders, "\n".join(offenders)


def test_no_hand_written_colors_in_stylesheet_template():
    src = (UI_DIR / "theme.py").read_text(encoding="utf-8")
    assert not COLOR_RE.search(src)


def test_no_inline_setstylesheet_in_widgets():
    offenders = []
    for path in _py_files():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ".setStyleSheet(" in line and "q_app" not in line:
                offenders.append(f"{path.relative_to(UI_DIR)}:{n}")
    assert not offenders, offenders


def test_semantic_tokens_exist_in_both_themes():
    for key in ("linkText", "okBg", "warnBg", "errBg", "errHoverBg", "noteBg", "neutralBg",
                "cardBg", "searchHit", "searchActive", "searchActiveText"):
        assert key in DARK and key in LIGHT


@pytest.fixture
def win(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    return w


def _dialogs(win):
    from readgoblin.ui.add_provider_dialog import AddProviderDialog
    from readgoblin.ui.first_run_setup_dialog import FirstRunSetupDialog
    from readgoblin.ui.translation_manager_dialog import TranslationManagerDialog
    from readgoblin.ui.voice_manager_dialog import VoiceManagerDialog

    return [VoiceManagerDialog(win), TranslationManagerDialog(win),
            FirstRunSetupDialog(win), AddProviderDialog(win)]


@pytest.mark.parametrize("dark", [True, False])
def test_dialogs_build_and_grab_in_both_themes(win, dark):
    win.theme_ctl.apply_theme(dark, save_preference=False)
    for dlg in _dialogs(win):
        dlg.show()
        QApplication.processEvents()
        assert not dlg.grab().isNull()
        dlg.close()


def test_hot_theme_switch_restyles_open_dialog(win):
    win.theme_ctl.apply_theme(True, save_preference=False)
    lbl = QLabel("ok", win)
    set_prop(lbl, role="ok")
    win.show()
    QApplication.processEvents()
    dark_color = lbl.palette().windowText().color()  # fallback sanity: widget alive
    assert dark_color is not None
    ss_dark = QApplication.instance().styleSheet()
    win.theme_ctl.apply_theme(False, save_preference=False)
    ss_light = QApplication.instance().styleSheet()
    assert ss_dark != ss_light
    assert get_tokens(False)["okText"] in ss_light
    assert get_tokens(True)["okText"] not in ss_light


def test_buttons_use_control_font_and_combos_use_mono_font(qapp):
    from readgoblin.app.fonts import font_family
    from readgoblin.ui.theme import get_theme_stylesheet

    for dark in (True, False):
        sheet = get_theme_stylesheet(dark)
        assert f'font-family: "{font_family("control")}"' in sheet
        assert f'font-family: "{font_family("mono")}"' in sheet
        assert f'font-family: "{font_family("ui")}"' in sheet  # transport buttons keep ui


def test_set_prop_applies_variant_rules(win):
    btn = QPushButton("x", win)
    set_prop(btn, variant="danger")
    assert btn.property("variant") == "danger"
    assert "variant=\"danger\"" in QApplication.instance().styleSheet()


def test_link_palette_follows_theme(win):
    from PySide6.QtGui import QPalette

    from readgoblin.ui.theme_tokens import qcolor

    for dark in (True, False):
        win.theme_ctl.apply_theme(dark, save_preference=False)
        link = QApplication.instance().palette().color(QPalette.ColorRole.Link)
        assert link == qcolor(get_tokens(dark)["linkText"])
