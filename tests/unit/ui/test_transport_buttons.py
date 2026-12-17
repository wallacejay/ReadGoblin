"""The transport buttons must not show hover tooltips."""

from readgoblin.ui.main_window import MainWindow


def test_transport_buttons_have_no_tooltips(qapp):
    w = MainWindow()
    try:
        for name in ("btn_prev", "btn_play_pause", "btn_stop", "btn_next"):
            assert getattr(w, name).toolTip() == "", name
    finally:
        w.close()
