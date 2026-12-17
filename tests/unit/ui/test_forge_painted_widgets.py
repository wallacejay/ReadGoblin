"""Token-driven painting of TransportSignButton and SeekSlider."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtGui import QPixmap

import readgoblin.ui.controls as controls_mod
import readgoblin.ui.seekbar as seekbar_mod
from readgoblin.ui.main_window import MainWindow


@pytest.mark.parametrize("module", [controls_mod, seekbar_mod], ids=["controls", "seekbar"])
def test_no_hardcoded_colors_in_painted_widgets(module):
    src = Path(module.__file__).read_text(encoding="utf-8")
    assert not re.search(r"QColor\(\s*[\"'#0-9]", src), "literal QColor found"
    assert not re.search(r"#[0-9a-fA-F]{6}\b", src), "literal hex color found"


@pytest.mark.parametrize("is_dark", [True, False], ids=["dark", "light"])
def test_transport_and_seek_paint_without_errors(qtbot, is_dark):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.resize(1240, 800)
    w.show()
    w.theme_ctl.apply_theme(is_dark)
    w.seek.setEnabled(True)
    w.seek.setValue(420)
    for state in (False, True):
        for b in (w.btn_prev, w.btn_play_pause, w.btn_stop, w.btn_next):
            b.setDown(state)
            pm = QPixmap(b.size())
            b.render(pm)
            assert not pm.isNull()
    pm = QPixmap(w.seek.size())
    w.seek.render(pm)
    assert not pm.isNull()


def test_walk_animation_contract_is_unchanged(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    seek = w.seek
    seek.start_walking(1000)
    assert seek._walk_timer.interval() == 1000
    assert seek._walk_frame == 0
    seek.step_walk()
    assert seek._walk_frame == 1
    seek.step_walk()
    assert seek._walk_frame == 0
    seek.stop_walking()
    assert not seek._walk_timer.isActive()
