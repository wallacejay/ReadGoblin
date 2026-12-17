"""
Unit tests for goblin mascot interactive animations, sound triggers, and relative path discovery.
"""

from pathlib import Path
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QMouseEvent
from readgoblin.ui.main_window import MainWindow


def test_mascot_paths_are_relative_and_exist(qapp):
    win = MainWindow()
    assert win._mascot_normal_path is not None
    assert win._mascot_normal_path.exists()
    assert "goblin_mascot.svg" in win._mascot_normal_path.name

    assert win._mascot_flare_path is not None
    assert win._mascot_flare_path.exists()
    assert "goblin_mascot_eye_flare_cruz.svg" in win._mascot_flare_path.name

    assert win._mascot_wink_path is not None
    assert win._mascot_wink_path.exists()
    assert "goblin_mascot_wink.svg" in win._mascot_wink_path.name

    assert win._flare_sound_path is not None
    assert win._flare_sound_path.exists()
    assert "goblin_flare.wav" in win._flare_sound_path.name

    assert win._wink_sound_path is not None
    assert win._wink_sound_path.exists()
    assert "goblin_wink.wav" in win._wink_sound_path.name


def test_mascot_single_click_flare_and_title_click_wink(qapp, monkeypatch):
    win = MainWindow()
    sounds_played = []
    monkeypatch.setattr(win, "_play_sound", lambda p: sounds_played.append(p.name if p else None))

    event_press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)

    # 1. Click mascot -> eye flare & flare sound (growl)
    win._on_mascot_pressed(event_press)
    assert win._pending_mascot_action == "flare"
    win._on_mascot_single_click()
    assert len(sounds_played) == 1
    assert "goblin_flare.wav" in sounds_played[0]
    assert win._mascot_revert_timer.isActive()
    win._revert_mascot_icon()

    # 2. Click title -> wink & chime sound
    win._on_title_pressed(event_press)
    assert win._pending_mascot_action == "wink"
    win._on_mascot_single_click()
    assert len(sounds_played) == 2
    assert "goblin_wink.wav" in sounds_played[1]
    assert win._mascot_revert_timer.isActive()
    win._revert_mascot_icon()
    assert win.lbl_mascot.pixmap() is not None


def test_mascot_double_click_opens_about(qapp, monkeypatch):
    win = MainWindow()
    about_opened = []
    monkeypatch.setattr(win, "_show_about_dialog", lambda: about_opened.append(True))

    # Simulate mouse press starting single click timer
    event_press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    win._on_mascot_pressed(event_press)
    assert win._mascot_click_timer.isActive()

    # Simulate double click before single click timer expires
    event_dbl = QMouseEvent(QMouseEvent.Type.MouseButtonDblClick, QPointF(5, 5), QPointF(5, 5), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    win._on_mascot_double_click(event_dbl)

    assert not win._mascot_click_timer.isActive()
    assert len(about_opened) == 1
