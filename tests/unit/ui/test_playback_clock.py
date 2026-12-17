"""Forge phase 6: LCD stopwatch (PlaybackClock) and its wiring."""

import pytest

from readgoblin.document.base import Document, DocumentFormat, ExtractedDocument
from readgoblin.ui.main_window import MainWindow
from readgoblin.ui.playback_clock import PlaybackClock, format_clock


def _extracted(text: str) -> ExtractedDocument:
    doc = Document(path="t.txt", name="t.txt", format=DocumentFormat.TXT, size_bytes=len(text))
    paras = [p for p in text.split("\n\n") if p.strip()]
    return ExtractedDocument(document=doc, original_text=text, cleaned_text=text, paragraphs=paras)


def test_format_clock():
    assert format_clock(0) == "00:00"
    assert format_clock(75.9) == "01:15"
    assert format_clock(3725) == "1:02:05"
    assert format_clock(-5) == "00:00"


def test_total_scales_inversely_with_speed():
    c = PlaybackClock(default_cps=10.0)
    assert c.total_seconds(1000, 1.0) == pytest.approx(100.0)
    assert c.total_seconds(1000, 2.0) == pytest.approx(50.0)
    assert c.total_seconds(0, 1.0) == 0.0


def test_elapsed_is_fraction_of_total_and_clamped():
    c = PlaybackClock(default_cps=10.0)
    assert c.elapsed_seconds(0.5, 1000, 1.0) == pytest.approx(50.0)
    assert c.elapsed_seconds(2.0, 1000, 1.0) == pytest.approx(100.0)
    assert c.elapsed_seconds(-1.0, 1000, 1.0) == 0.0


def test_observe_calibrates_and_ignores_bad_samples():
    c = PlaybackClock(default_cps=10.0)
    c.observe(3, 5.0, 1.0)  # too short
    c.observe(100, 0.0, 1.0)  # no duration
    assert c.cps == 10.0
    for _ in range(40):  # 100 chars in 4 s at 2.0x -> 50 cps at 1.0x
        c.observe(100, 4.0, 2.0)
    assert c.cps == pytest.approx(50.0, rel=0.02)
    c.reset()
    assert c.cps == 10.0


@pytest.fixture
def win(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    w.coord.extracted = _extracted("Primero.\n\n" + "Segundo parrafo mas largo. " * 20)
    w._refresh_seek()
    return w


def test_clock_zero_without_document(qtbot):
    w = MainWindow(testing_mode=True, skip_first_run_check=True)
    qtbot.addWidget(w)
    assert w.lcd_panel.clock.text() == "00:00"


def test_clock_follows_seek_value(win):
    win.seek.setValue(0)
    win._update_seek_label()
    assert win.lcd_panel.clock.text() == "00:00"
    win.seek.setValue(win.seek.maximum() // 2)
    win._update_seek_label()
    half = win.lcd_panel.clock.text()
    win.seek.setValue(win.seek.maximum())
    win._update_seek_label()
    full = win.lcd_panel.clock.text()
    assert half != "00:00" and full != half
    assert win.lcd_panel.clock.toolTip() == ""  # the clock shows no hover text


def test_clock_recalculates_on_speed_change(win):
    win.seek.setValue(win.seek.maximum())
    win._update_seek_label()
    t1 = win.lcd_panel.clock.text()
    win.slider.setValue(20)  # 2.0x
    win.playback_ctl.on_speed(20)
    t2 = win.lcd_panel.clock.text()

    def secs(t):
        m, s = t.split(":")[-2:]
        return int(m) * 60 + int(s)

    assert secs(t2) < secs(t1)


def test_stop_resets_clock(win):
    win.seek.setValue(win.seek.maximum())
    win._update_seek_label()
    assert win.lcd_panel.clock.text() != "00:00"
    win.playback_ctl.on_stop()
    assert win.lcd_panel.clock.text() == "00:00"


def test_phrase_started_calibrates(win):
    before = win.playback_clock.cps
    win.playback_ctl.on_phrase_started(0, 0, "x" * 200, 0, 5.0)
    assert win.playback_clock.cps != before


# --- Continuous display (SmoothElapsed) ---------------------------------------------------------------


def _run(smooth, start, seconds, step=0.25):
    """Advance a running clock in small steps like the UI timer; return the shown values."""
    shown = []
    t = start
    while t < start + seconds - 1e-9:
        t += step
        shown.append(smooth.value(t))
    return t, shown


def test_smooth_clock_runs_with_real_time_between_estimates():
    from readgoblin.ui.playback_clock import SmoothElapsed

    smooth = SmoothElapsed()
    smooth.set_target(10.0, 0.0, limit=100.0)
    smooth.start(0.0)
    _, shown = _run(smooth, 0.0, 4.0)
    assert shown == sorted(shown)  # never goes backwards
    assert abs(shown[-1] - 14.0) < 1e-6  # four real seconds later, four seconds more


def test_smooth_clock_blends_small_corrections_without_going_back():
    from readgoblin.ui.playback_clock import SmoothElapsed

    smooth = SmoothElapsed()
    smooth.set_target(10.0, 0.0, limit=100.0)
    smooth.start(0.0)
    t, _ = _run(smooth, 0.0, 2.0)  # shows 12
    smooth.set_target(10.5, t)  # the next paragraph says we were a bit ahead
    assert abs(smooth.value(t) - 12.0) < 1e-6  # no jump back
    t, shown = _run(smooth, t, 6.0)
    assert shown == sorted(shown)
    true_value = 10.5 + 6.0
    assert abs(shown[-1] - true_value) < 0.6  # converged close to the new estimate


def test_smooth_clock_catches_up_when_behind():
    from readgoblin.ui.playback_clock import SmoothElapsed

    smooth = SmoothElapsed()
    smooth.set_target(10.0, 0.0, limit=100.0)
    smooth.start(0.0)
    t, _ = _run(smooth, 0.0, 1.0)
    smooth.set_target(14.0, t)  # behind by 3 s: blended, not jumped
    assert abs(smooth.value(t) - 11.0) < 1e-6
    t, shown = _run(smooth, t, 8.0)
    assert abs(shown[-1] - (14.0 + 8.0)) < 0.6


def test_smooth_clock_jumps_for_large_changes_and_when_stopped():
    from readgoblin.ui.playback_clock import SmoothElapsed

    smooth = SmoothElapsed()
    smooth.set_target(10.0, 0.0, limit=500.0)
    smooth.start(0.0)
    smooth.set_target(60.0, 1.0)  # NEXT / seek: shown at once
    assert smooth.value(1.0) == 60.0
    smooth.set_target(40.0, 1.0, jump=True)  # speed change
    assert smooth.value(1.0) == 40.0
    smooth.stop(1.0)
    assert smooth.value(5.0) == 40.0  # paused: frozen
    smooth.set_target(42.0, 5.0)  # moved while paused: shown at once
    assert smooth.value(9.0) == 42.0


def test_smooth_clock_never_passes_the_total():
    from readgoblin.ui.playback_clock import SmoothElapsed

    smooth = SmoothElapsed()
    smooth.set_target(58.0, 0.0, limit=60.0)
    smooth.start(0.0)
    _, shown = _run(smooth, 0.0, 10.0)
    assert max(shown) == 60.0


def test_lcd_clock_runs_between_paragraphs_and_freezes_on_pause(win, monkeypatch):
    from readgoblin.app.state import AppState
    from readgoblin.ui.controllers import playback_controller as pc

    clock_now = {"t": 100.0}
    monkeypatch.setattr(pc.time, "monotonic", lambda: clock_now["t"])
    ctl = win.playback_ctl
    win.seek.setValue(0)
    win._update_seek_label()
    assert win.lcd_panel.clock.text() == "00:00"

    win.coord.state.state = AppState.PLAYING
    ctl._tick_clock()  # reading starts
    clock_now["t"] += 7.0
    ctl._tick_clock()
    assert win.lcd_panel.clock.text() == "00:07"  # moves with real time, no paragraph change needed

    win.coord.state.state = AppState.PAUSED
    ctl._tick_clock()
    clock_now["t"] += 30.0
    ctl._tick_clock()
    assert win.lcd_panel.clock.text() == "00:07"  # frozen while paused


def test_calibration_settles_instead_of_following_the_last_phrase():
    c = PlaybackClock(default_cps=15.0)
    for i in range(60):  # phrases alternate between a slow and a fast pace (10 and 20 cps)
        c.observe(100, 10.0 if i % 2 == 0 else 5.0, 1.0)
    before = c.cps
    c.observe(100, 10.0, 1.0)  # one more slow phrase
    assert abs(c.cps - before) / before < 0.02  # the rate barely moves once settled
    assert 12.0 < c.cps < 14.5  # about 6000 chars over 450 s, with the 3 s prior


def _clock_seconds(text):
    parts = [int(p) for p in text.split(":")]
    return parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]


def test_the_same_word_shows_the_same_time(win, monkeypatch):
    """Clicking the same word again gives the same clock, wherever the reading came from."""
    from readgoblin.ui.controllers import playback_controller as pc

    monkeypatch.setattr(pc.time, "monotonic", lambda: 100.0)
    ctl = win.playback_ctl
    long_chunk = win.coord.get_chunks()[1]
    phrase = long_chunk.split(". ")[3] + "."
    def seconds_for(text):
        # Audio length of a phrase at the current estimated rate.
        return len(text) / win.playback_clock.cps

    ctl._clock_snap = True  # what launch_worker does when reading starts at a word
    ctl.on_phrase_started(1, 3, phrase, 2, seconds_for(phrase))
    first = _clock_seconds(win.lcd_panel.clock.text())

    ctl._clock_snap = True  # jump back to the start, then to the same word again
    ctl.on_phrase_started(0, 0, "Primero.", 0, seconds_for("Primero."))
    ctl._clock_snap = True
    ctl.on_phrase_started(1, 3, phrase, 2, seconds_for(phrase))
    again = _clock_seconds(win.lcd_panel.clock.text())
    assert first > 0
    assert abs(again - first) <= 1
