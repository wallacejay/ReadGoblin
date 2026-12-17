"""Tests for the non-modal missing-voice alert."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QDialog, QWidget

from readgoblin.app import missing_voice as mv
from readgoblin.app.settings import app_settings
from readgoblin.app.state import AppState
from readgoblin.speech.base import Voice
from readgoblin.ui.missing_voice_alert import maybe_show_missing_voice_alert


class _State:
    def __init__(self, state=AppState.READY):
        self.state = state


class _Coord:
    def __init__(self, state=AppState.READY):
        self.state = _State(state)


class FakeWindow(QWidget):
    """Just the attributes the alert reads from the main window."""

    def __init__(self, voices=(), state=AppState.READY, worker=None):
        super().__init__()
        self.voices = list(voices)
        self.coord = _Coord(state)
        self.worker = worker
        self.opened_manager = 0

    def _open_voice_manager(self):
        self.opened_manager += 1


def _voice(lang):
    return Voice(id=f"v-{lang}", name=lang, language=lang, engine="piper", available=True)


@pytest.fixture(autouse=True)
def _clean():
    app_settings().remove(mv.SUPPRESS_KEY)
    yield
    app_settings().remove(mv.SUPPRESS_KEY)


def _window(qtbot, **kwargs):
    win = FakeWindow(**kwargs)
    qtbot.addWidget(win)
    return win


def test_shows_a_non_modal_alert_when_the_language_has_no_voice(qtbot):
    win = _window(qtbot, voices=[_voice("en")])
    assert maybe_show_missing_voice_alert(win, "fr") is True
    box = win._missing_voice_box
    assert isinstance(box, QDialog)
    assert not box.isModal()
    assert "French" in box.lbl_message.text()
    box.close()


def test_no_alert_when_a_voice_exists(qtbot):
    win = _window(qtbot, voices=[_voice("es")])
    assert maybe_show_missing_voice_alert(win, "es") is False
    assert getattr(win, "_missing_voice_box", None) is None


@pytest.mark.parametrize("state", [AppState.PLAYING, AppState.PAUSED])
def test_never_interrupts_a_playback_session(qtbot, state):
    win = _window(qtbot, state=state)
    assert maybe_show_missing_voice_alert(win, "fr") is False


def test_skipped_while_a_speech_worker_exists(qtbot):
    win = _window(qtbot, worker=object())
    assert maybe_show_missing_voice_alert(win, "fr") is False


def test_skipped_in_testing_mode(qtbot):
    win = _window(qtbot)
    win.is_testing_environment = True
    assert maybe_show_missing_voice_alert(win, "fr") is False


def test_only_one_alert_at_a_time(qtbot):
    win = _window(qtbot)
    assert maybe_show_missing_voice_alert(win, "fr") is True
    assert maybe_show_missing_voice_alert(win, "de") is False
    win._missing_voice_box.close()


def test_dont_show_again_is_saved_and_the_menu_action_unchecked(qtbot):
    from PySide6.QtGui import QAction

    win = _window(qtbot)
    win.action_missing_voice_alert = QAction("alert", win)
    win.action_missing_voice_alert.setCheckable(True)
    win.action_missing_voice_alert.setChecked(True)
    assert maybe_show_missing_voice_alert(win, "fr") is True
    box = win._missing_voice_box
    box.chk_dont_show.setChecked(True)
    box.close()
    assert mv.is_alert_suppressed() is True
    assert win.action_missing_voice_alert.isChecked() is False
    assert not win._missing_voice_box.isVisible()
    assert maybe_show_missing_voice_alert(win, "fr") is False


def test_closing_without_the_checkbox_keeps_alerts_on(qtbot):
    win = _window(qtbot)
    assert maybe_show_missing_voice_alert(win, "fr") is True
    win._missing_voice_box.close()
    assert mv.is_alert_suppressed() is False
    assert not win._missing_voice_box.isVisible()


def test_open_voice_manager_button_calls_the_window(qtbot):
    win = _window(qtbot)
    assert maybe_show_missing_voice_alert(win, "fr") is True
    box = win._missing_voice_box
    box.btn_manage.click()
    assert win.opened_manager == 1
    box.close()


def test_alert_can_be_shown_again_after_closing(qtbot):
    win = _window(qtbot)
    assert maybe_show_missing_voice_alert(win, "fr") is True
    first = win._missing_voice_box
    first.close()
    assert maybe_show_missing_voice_alert(win, "de") is True
    assert win._missing_voice_box is first  # one persistent dialog, reused
    assert "German" in first.lbl_message.text()
    first.close()
