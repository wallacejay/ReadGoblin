"""Hover tooltips: only the ones the interface keeps are shown."""
import pytest

from readgoblin.ui.main_window import MainWindow

LONG = "Quantum_Optics_Lecture_Notes_Final_2026_revision_3.pdf"

NO_TOOLTIP = (
    "lbl_mascot",  # goblin icon
    "lbl_app_title",  # "ReadGoblin" wordmark
    "vol_slider",
    "lbl_volume",
    "slider",  # speed slider
    "lbl_speed",
)


@pytest.fixture
def win(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    return w


@pytest.mark.parametrize("name", NO_TOOLTIP)
def test_widget_shows_no_tooltip(win, name):
    assert getattr(win, name).toolTip() == ""


def test_voice_list_shows_no_generic_tooltip(win):
    win._piper_missing = False
    win._refresh_voices()
    assert win.voice_combo.toolTip() == ""


def test_kept_tooltips(win):
    win.lbl_name.setText(LONG)
    assert win.lbl_name.toolTip() == LONG  # the full name, even when abbreviated
    assert win.btn_clear_doc.toolTip()
    assert win.btn_cancel_task.toolTip()


def test_document_name_placeholder_has_no_tooltip(win):
    win.lbl_name.setText("No document")
    assert win.lbl_name.toolTip() == ""
