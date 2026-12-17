"""Forge fixes: the header never overlaps or squashes the document name, even at minimum width."""
import pytest
from PySide6.QtWidgets import QApplication

from readgoblin.ui.lcd_display import LCD_WIDTH
from readgoblin.ui.main_window import MAX_NAME_CHARS, MainWindow, abbreviate_name

NAMES = ("btn_open", "lbl_name", "btn_clear_doc", "btn_cancel_task", "lcd_panel", "btn_menu")
LONG = "Quantum_Optics_Lecture_Notes_Final_2026_revision_3.pdf"

STATES = {
    "idle": dict(doc=False, task=False),
    "long_doc": dict(doc=True, task=False),
    "task": dict(doc=False, task=True),
    "long_doc_task": dict(doc=True, task=True),
}


@pytest.mark.parametrize("dark", [True, False], ids=["dark", "light"])
@pytest.mark.parametrize("state", list(STATES))
def test_header_fits_at_minimum_width(qtbot, dark, state):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.theme_ctl.apply_theme(dark, save_preference=False)
    if STATES[state]["doc"]:
        w.lbl_name.setText(LONG)
        w.btn_clear_doc.show()
    if STATES[state]["task"]:
        w.btn_cancel_task.show()
    w.resize(w.minimumSize())
    w.show()
    for _ in range(6):
        QApplication.processEvents()

    deck = w.header_deck
    rects = {}
    for name in NAMES:
        wid = getattr(w, name)
        if not wid.isVisible():
            continue
        top_left = wid.mapTo(deck, wid.rect().topLeft())
        rects[name] = (top_left.x(), top_left.x() + wid.width())
        # never squashed below its own minimum
        assert wid.width() >= wid.minimumSizeHint().width(), f"{name} is squashed"
        assert top_left.x() >= 0 and top_left.x() + wid.width() <= deck.width(), f"{name} sticks out"

    spans = sorted(rects.items(), key=lambda kv: kv[1][0])
    for (n1, (_, r1)), (n2, (l2, _)) in zip(spans, spans[1:]):
        assert r1 <= l2 + 1, f"{n1} overlaps {n2}"
    assert w.lbl_name.width() >= min(150, w.lbl_name.sizeHint().width())
    assert w.lcd_panel.width() == LCD_WIDTH  # the LCD never shrinks or grows
    if STATES[state]["task"]:
        assert w.btn_cancel_task.isVisible()


def test_minimum_window_width_is_1180(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    assert w.minimumWidth() == 1180


def test_abbreviate_name_rules():
    assert MAX_NAME_CHARS == 25
    assert abbreviate_name("a.txt") == "a.txt"
    assert abbreviate_name("x" * 25) == "x" * 25  # exactly 25 (spaces count) stays whole
    assert abbreviate_name("x" * 26) == "x" * 11 + "..." + "x" * 11
    assert abbreviate_name("documento de trabajo final.pdf") == "documento d...o final.pdf"
    short = abbreviate_name(LONG)
    assert short == "Quantum_Opt...ision_3.pdf"
    assert len(short) == 25


def test_name_is_abbreviated_and_clear_keeps_a_constant_gap(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.resize(w.minimumSize())
    w.show()
    gaps, widths = set(), []
    for name in ("a.txt", "informe final.pdf", LONG):
        w.lbl_name.setText(name)
        w.btn_clear_doc.show()
        for _ in range(4):
            QApplication.processEvents()
        assert w.lbl_name.text() == name  # the full name stays available
        assert w.lbl_name.toolTip() == name
        end_of_name = w.lbl_name.mapTo(w.header_deck, w.lbl_name.rect().topRight()).x()
        clear_x = w.btn_clear_doc.mapTo(w.header_deck, w.btn_clear_doc.rect().topLeft()).x()
        gaps.add(clear_x - end_of_name)
        widths.append(w.lbl_name.width())
    assert len(gaps) == 1, f"Clear distance to the name changed: {sorted(gaps)}"
    assert widths[0] < widths[1] < widths[2], f"label should follow the text width: {widths}"


def test_lcd_stays_put_in_every_state(qtbot):
    """At minimum width the LCD keeps one position (Cancel appearing must not push it)."""
    lcd_x = set()
    for cfg in STATES.values():
        w = MainWindow(testing_mode=True, skip_first_run_check=True)
        qtbot.addWidget(w)
        if cfg["doc"]:
            w.lbl_name.setText(LONG)
            w.btn_clear_doc.show()
        if cfg["task"]:
            w.btn_cancel_task.show()
        w.resize(w.minimumSize())
        w.show()
        for _ in range(6):
            QApplication.processEvents()
        lcd_x.add(w.lcd_panel.mapTo(w.header_deck, w.lcd_panel.rect().topLeft()).x())
    assert len(lcd_x) == 1, f"LCD moved between states: {sorted(lcd_x)}"


@pytest.mark.parametrize("name", ["No document", "a.txt", "informe final.pdf", "x" * 25, "\U0001F4CB Pasted Text"])
def test_names_within_the_limit_are_never_cut(qtbot, name):
    from PySide6.QtWidgets import QLabel

    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.resize(w.minimumSize())
    w.show()
    w.lbl_name.setText(name)
    for _ in range(6):
        QApplication.processEvents()
    assert QLabel.text(w.lbl_name) == name  # what is painted, not the stored full name
