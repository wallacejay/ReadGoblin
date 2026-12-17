"""
Composite LCD display for the Forge header, in two rows:

    [ status ]  [ clock ]
    [ spectrum analyzer (full width) ]

LcdDisplay exposes the status label as `status` (MainWindow.lbl_status), the
clock label as `clock` (`set_clock_text`) and the analyzer as `spectrum`. The
glow of the two text labels uses one QGraphicsDropShadowEffect each.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from readgoblin.app.fonts import font_family
from readgoblin.speech.audio_tap import NUM_BANDS
from readgoblin.ui.spectrum_widget import NUM_CELLS, SpectrumWidget
from readgoblin.ui.theme_tokens import get_tokens, qcolor

LCD_HEIGHT = 64
LCD_FONT_PX = 26
LCD_MIN_FONT_PX = 14
LCD_TASK_FONT_PX = 14  # fixed size for task statuses (export, translate, load)
LCD_LETTER_SPACING = 114.0  # percent (0.14 em)
LCD_WIDTH = 220  # fixed: the LCD never changes size (Cancel appears beside it)
CLOCK_WIDTH = 72
DEMO_LEVELS = (3, 5, 6, 4, 6, 5, 3, 4, 5, 3, 2, 4)  # canned levels for review snapshots


def is_progress_text(text: str) -> bool:
    """Progress messages (LOADING 40% [...], EXPORT 7%, TRANSLATING 3%, DOWNLOADING MODEL…) are small;
    every other status (IDLE, PLAYING, PDF LOADED, errors...) is shown at the big size."""
    return "%" in text or text.endswith("\u2026")


def _lcd_font(px: int) -> QFont:
    font = QFont(font_family("lcd"))
    font.setBold(True)
    font.setPixelSize(px)
    font.setLetterSpacing(QFont.PercentageSpacing, LCD_LETTER_SPACING)
    return font


class LcdLabel(QLabel):
    """LCD text label that shrinks its font so the text always fits its width."""

    progress_changed = Signal(bool)  # True while a progress message (small font) is shown

    def __init__(self, text: str = "", parent: QWidget | None = None, track_progress: bool = False) -> None:
        super().__init__(text, parent)
        self._px = LCD_FONT_PX
        self._fixed_px: int | None = None
        self._track_progress = track_progress
        self._small = False
        self._apply_font()
        self._fit_font()

    def set_fixed_px(self, px: int | None) -> None:
        """Pin the font size (None returns to fit-to-width)."""
        self._fixed_px = px
        self._fit_font()

    def setText(self, text: str) -> None:
        super().setText(text)
        if self._track_progress:
            # The size follows the text shown, whoever sets it (task, player flash, badge, error).
            small = is_progress_text(text)
            self._fixed_px = LCD_TASK_FONT_PX if small else None
            if small != self._small:
                self._small = small
                self.progress_changed.emit(small)
        self._fit_font()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_font()

    def _fit_font(self) -> None:
        avail = max(0, self.width() - 2)
        text = self.text()
        px = LCD_FONT_PX
        if self._fixed_px is not None:
            px = self._fixed_px
        elif avail > 0 and text:
            while px > LCD_MIN_FONT_PX and QFontMetrics(_lcd_font(px)).horizontalAdvance(text) > avail:
                px -= 1
        self._px = px
        self._apply_font()

    def _apply_font(self) -> None:
        # The app stylesheet resets the font on style changes; re-assert ours.
        font = _lcd_font(self._px)
        cur = self.font()
        if cur.pixelSize() != font.pixelSize() or cur.family() != font.family():
            self.setFont(font)

    def event(self, e) -> bool:
        handled = super().event(e)
        if e.type() in (QEvent.StyleChange, QEvent.Polish, QEvent.Show):
            self._apply_font()
        return handled


class LcdDisplay(QFrame):
    """Sunken two-row LCD: status + clock on top, spectrum analyzer below."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("lcd_frame")
        self.setFixedSize(LCD_WIDTH, LCD_HEIGHT)

        self.status = LcdLabel("IDLE", track_progress=True)
        self.status.setObjectName("lcd_display")
        self.status.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self.clock = LcdLabel("00:00")
        self.clock.setObjectName("lcd_clock")
        self.clock.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.clock.setFixedWidth(CLOCK_WIDTH)

        self.spectrum = SpectrumWidget()
        self.spectrum.set_source()

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self.status.progress_changed.connect(self._on_progress_changed)
        top.addWidget(self.status, 1)
        top.addWidget(self.clock)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 4, 12, 5)
        lay.setSpacing(2)
        lay.addLayout(top)
        lay.addWidget(self.spectrum)

        self._glow: list[QGraphicsDropShadowEffect] = []
        for label in (self.status, self.clock):
            fx = QGraphicsDropShadowEffect(label)
            fx.setBlurRadius(10)
            fx.setOffset(0, 0)
            label.setGraphicsEffect(fx)
            self._glow.append(fx)
        self.apply_tokens(get_tokens(True))

    def set_clock_text(self, text: str) -> None:
        self.clock.setText(text)

    def _on_progress_changed(self, small: bool) -> None:
        """While a progress message is shown the clock hides so the text can use the full row."""
        self.clock.setVisible(not small)

    def apply_tokens(self, tokens: dict) -> None:
        """Refresh the glow color and spectrum colors from the active theme tokens."""
        for fx in self._glow:
            fx.setColor(qcolor(tokens["lcdGlow"]))
        self.spectrum.apply_tokens(tokens)

    def set_demo_state(self, text: str, playing: bool | None = None) -> None:
        """Static state for review snapshots: status text plus a canned spectrum."""
        self.status.setText(text)
        if playing:
            levels = [min(NUM_CELLS, v) for v in DEMO_LEVELS][:NUM_BANDS]
            self.spectrum.set_levels(levels + [0] * (NUM_BANDS - len(levels)))
        else:
            self.spectrum.clear()
