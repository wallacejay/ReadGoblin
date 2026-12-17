"""
Spectrum analyzer display for the Forge LCD.

SpectrumWidget draws NUM_BANDS vertical bars of NUM_CELLS cells each, spread
across the full width of the widget. A bar shows `level` lit cells
(0..NUM_CELLS): green for the lower cells, amber for the middle ones and red
for the top ones, over a dim "off" cell. All colors come from the theme
tokens (eq*). The widget only displays levels; the audio analysis that drives
it lives in the playback layer (speech/audio_tap.py).
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from readgoblin.speech.audio_tap import NUM_BANDS, AudioTap, SpectrumSmoother, get_audio_tap
from readgoblin.ui.theme_tokens import get_tokens, qcolor

NUM_CELLS = 6
WARN_FROM = 3  # first amber cell index
PEAK_FROM = 5  # first red cell index

HEIGHT = 22
CELL_H = 2.0
CELL_GAP = 1.0
BAND_GAP = 2.0
PAD_X, PAD_Y = 4.0, 2.0
BORDER = 1.0
MIN_WIDTH = 120
HINT_WIDTH = 220
FRAME_MS = 33  # ~30 fps


class SpectrumWidget(QWidget):
    """Bar-cell spectrum display (levels in 0..NUM_CELLS per band), full-width."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("lcd_spectrum")
        self._levels: list[int] = [0] * NUM_BANDS
        self._tokens = get_tokens(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(HEIGHT)
        self.setMinimumWidth(MIN_WIDTH)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self._tap: AudioTap | None = None
        self._smoother = SpectrumSmoother(cells=NUM_CELLS)
        self._last_tick = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

    def sizeHint(self) -> QSize:
        return QSize(HINT_WIDTH, HEIGHT)

    def set_source(self, tap: AudioTap | None = None) -> None:
        """Drive the bars from an AudioTap (default: the process-wide one)."""
        self._tap = tap if tap is not None else get_audio_tap()
        self._last_tick = time.monotonic()
        if self.isVisible():
            self._timer.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._tap is not None:
            self._last_tick = time.monotonic()
            self._timer.start()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._last_tick = now - self._last_tick, now
        if self._tap is None:
            return
        if self._smoother.idle and not self._tap.active:
            return  # nothing sounding and nothing falling: no work, no repaint
        self.set_levels(self._smoother.step(self._tap.levels(), dt))

    @property
    def levels(self) -> list[int]:
        return list(self._levels)

    def set_levels(self, levels: Sequence[float]) -> None:
        """Set the lit-cell count of each band (values are clamped to 0..NUM_CELLS)."""
        vals = [max(0, min(NUM_CELLS, round(v))) for v in list(levels)[:NUM_BANDS]]
        vals += [0] * (NUM_BANDS - len(vals))
        if vals != self._levels:
            self._levels = vals
            self.update()

    def clear(self) -> None:
        """Turn every cell off."""
        self.set_levels([0] * NUM_BANDS)

    def apply_tokens(self, tokens: dict) -> None:
        self._tokens = tokens
        self.update()

    def paintEvent(self, event) -> None:  # noqa: ARG002 - Qt signature
        t = self._tokens
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(qcolor(t["eqBorder"]))
        p.setBrush(qcolor(t["eqBg"]))
        p.drawRoundedRect(outer, 1.0, 1.0)

        off = qcolor(t["eqOff"])
        lit = qcolor(t["eqLit"])
        warn = qcolor(t["eqWarn"])
        peak = qcolor(t["eqPeak"])
        inner_w = self.width() - 2 * (BORDER + PAD_X)
        band_w = (inner_w - (NUM_BANDS - 1) * BAND_GAP) / NUM_BANDS
        bottom = self.height() - PAD_Y - BORDER
        p.setPen(Qt.NoPen)
        for b in range(NUM_BANDS):
            x = BORDER + PAD_X + b * (band_w + BAND_GAP)
            for c in range(NUM_CELLS):
                y = bottom - (c + 1) * CELL_H - c * CELL_GAP
                if c < self._levels[b]:
                    color = peak if c >= PEAK_FROM else warn if c >= WARN_FROM else lit
                else:
                    color = off
                p.setBrush(color)
                p.drawRoundedRect(QRectF(x, y, band_w, CELL_H), 0.5, 0.5)
        p.end()
