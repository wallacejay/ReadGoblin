"""Forge phase 5: composite LCD (status + clock slot + spectrum slot)."""

import pytest
from PySide6.QtWidgets import QGraphicsDropShadowEffect

from readgoblin.ui.lcd_display import LcdDisplay
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.spectrum_widget import NUM_BANDS, NUM_CELLS, SpectrumWidget


def test_lcd_is_two_rows_and_compact(qtbot):
    lcd = LcdDisplay()
    qtbot.addWidget(lcd)
    lcd.show()
    qtbot.waitUntil(lambda: lcd.spectrum.isVisible(), timeout=2000)
    assert lcd.height() == 64
    # spectrum sits on a row below the status and clock labels
    assert lcd.spectrum.y() >= lcd.status.y() + lcd.status.height()
    # status and clock share the top row
    assert lcd.clock.y() == lcd.status.y()
    # the wide spectrum fills the width of the LCD
    assert lcd.spectrum.width() >= lcd.width() - 40
    assert lcd.sizeHint().width() <= 280


@pytest.fixture
def win(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    return w


def test_main_window_exposes_lcd_panel(win):
    assert isinstance(win.lcd_panel, LcdDisplay)
    assert win.lbl_status is win.lcd_panel.status
    assert win.lbl_status.text() == "IDLE"
    assert win.lcd_panel.clock.text() == "00:00"


def test_status_text_still_settable(win):
    win.lbl_status.setText("PIPER MISSING")
    assert win.lbl_status.text() == "PIPER MISSING"


def test_clock_slot(qtbot):
    lcd = LcdDisplay()
    qtbot.addWidget(lcd)
    lcd.set_clock_text("01:23")
    assert lcd.clock.text() == "01:23"


def test_exactly_two_glow_effects(win):
    fx = [w.graphicsEffect() for w in win.lcd_panel.findChildren(object)
          if hasattr(w, "graphicsEffect") and w.graphicsEffect() is not None]
    assert len(fx) == 2
    assert all(isinstance(f, QGraphicsDropShadowEffect) for f in fx)


@pytest.mark.parametrize("dark", [True, False])
def test_theme_switch_recolors_glow(win, dark):
    from readgoblin.ui.theme_tokens import get_tokens, qcolor
    win.theme_ctl.apply_theme(dark, save_preference=False)
    expected = qcolor(get_tokens(dark)["lcdGlow"]).name()
    assert win.lcd_panel.status.graphicsEffect().color().name() == expected


def test_spectrum_levels_clamped(qtbot):
    sp = SpectrumWidget()
    qtbot.addWidget(sp)
    sp.set_levels([-3, 0, 4, 99, 2.4])
    assert sp.levels == [0, 0, 4, NUM_CELLS, 2] + [0] * (NUM_BANDS - 5)
    assert len(sp.levels) == NUM_BANDS
    sp.clear()
    assert sp.levels == [0] * NUM_BANDS


def test_spectrum_paints_both_themes(qtbot):
    from readgoblin.ui.theme_tokens import get_tokens
    sp = SpectrumWidget()
    qtbot.addWidget(sp)
    sp.set_levels([8] * NUM_BANDS)
    for dark in (True, False):
        sp.apply_tokens(get_tokens(dark))
        assert not sp.grab().isNull()


def test_long_status_shrinks_font(win):
    lbl = win.lbl_status
    win.show()
    base = lbl.font().pixelSize()
    lbl.setText("PIPER MISSING")
    assert lbl.font().pixelSize() < base
    lbl.setText("IDLE")
    assert lbl.font().pixelSize() == base


def test_task_font_is_pinned_then_fits_again(qtbot):
    from readgoblin.ui.lcd_display import LCD_FONT_PX, LCD_TASK_FONT_PX, LcdLabel

    lbl = LcdLabel("PLAYING")
    qtbot.addWidget(lbl)
    lbl.setFixedWidth(150)
    lbl.show()
    lbl.set_fixed_px(LCD_TASK_FONT_PX)
    lbl.setText("TRANSLATING 47%")
    assert lbl.font().pixelSize() == LCD_TASK_FONT_PX
    lbl.set_fixed_px(None)
    lbl.setText("PLAYING")
    assert lbl.font().pixelSize() == LCD_FONT_PX


def test_status_size_follows_the_text_not_the_task(qtbot):
    """Progress messages are small; PDF LOADED / PLAYING / STOPPED are always big, even mid-task."""
    from PySide6.QtWidgets import QApplication

    from readgoblin.ui.lcd_display import LCD_FONT_PX, LCD_TASK_FONT_PX
    from readgoblin.ui.main_window import MainWindow

    win = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(win)
    win.show()
    st, clock = win.lbl_status, win.lcd_panel.clock

    def px():
        QApplication.processEvents()
        return st.font().pixelSize()

    assert px() == LCD_FONT_PX  # IDLE at startup

    # Open document: LOADING is small, the LOADED badge is big from its very first frame.
    win._start_task_lcd("doc_load", "LOADING 0% [        ]")
    assert px() == LCD_TASK_FONT_PX and clock.isHidden()
    win._update_task_lcd("LOADING 60% [█████   ]")
    assert px() == LCD_TASK_FONT_PX
    win._update_task_lcd("PDF LOADED", force=True)
    badge_px = px()
    assert badge_px > LCD_TASK_FONT_PX and not clock.isHidden()
    win._stop_task_lcd()
    st.setText("PDF LOADED")
    assert px() == badge_px  # no size jump when the task ends

    # Translation running: PLAYING / STOPPED flashes stay big, the progress returns small.
    win._start_task_lcd("translate", "TRANSLATING 47%")
    assert px() == LCD_TASK_FONT_PX
    for word in ("PLAYING", "STOPPED"):
        win._flash_player_action(word)
        assert st.text() == word and px() == LCD_FONT_PX and not clock.isHidden()
    win._on_lcd_cycle_tick()
    assert st.text() == "TRANSLATING 47%" and px() == LCD_TASK_FONT_PX and clock.isHidden()


def test_short_notices_keep_the_large_font(win):
    """Completion and warning notices are short enough to avoid the 14 px minimum."""
    from readgoblin.ui.lcd_display import LCD_MIN_FONT_PX

    win.show()
    for text in ("EXPORT DONE", "TRANSLATED", "PIPER MISSING", "BAD ALPHABET"):
        win.lbl_status.setText(text)
        assert win.lbl_status.font().pixelSize() > LCD_MIN_FONT_PX, text


def test_position_readout_matches_volume_and_speed(win):
    win.show()
    ref = win.lbl_volume.font()
    for lbl in (win.lbl_seek, win.lbl_speed):
        f = lbl.font()
        assert (f.family(), f.pixelSize(), f.bold()) == (ref.family(), ref.pixelSize(), ref.bold())
