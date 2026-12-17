"""
Custom seek bar slider with chapter tick marks, section title resolution,
and animated walking goblin progress indicator.

Maps discrete paragraph chunk indices to high-resolution slider values (0-1000)
and renders chapter tick marks, custom golden play-button progress fill,
and a 2-frame walking goblin sprite along the track.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QPainter, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSlider, QStyle, QStyleOptionSlider, QToolTip

from readgoblin.text.normalize import truncate_title
from readgoblin.ui.theme_tokens import qcolor, qgradient, widget_tokens


def _find_svg_icon(name: str) -> Path | None:
    """Locate an SVG icon across standard resource directories."""
    import sys
    if hasattr(sys, "_MEIPASS"):
        for sub in ("resources/icons", "src/readgoblin/resources/icons", "resources/icons/backup"):
            p = Path(sys._MEIPASS) / sub / name
            if p.exists():
                return p
    if getattr(sys, "frozen", False):
        exe_parent = Path(sys.executable).resolve().parent
        for sub in ("resources/icons", "resources/icons/backup"):
            p = exe_parent / sub / name
            if p.exists():
                return p
    here = Path(__file__).resolve()
    for parent in here.parents:
        p = parent / "resources" / "icons" / name
        if p.exists():
            return p
        p2 = parent / "src" / "readgoblin" / "resources" / "icons" / name
        if p2.exists():
            return p2
        p_backup = parent / "resources" / "icons" / "backup" / name
        if p_backup.exists():
            return p_backup
    return None


def chunk_to_slider(index: int, total: int, maximum: int = 1000) -> int:
    """
    Map a zero-based chunk index to a continuous integer slider value.

    Purpose:
        Scales discrete paragraph positions into the high-resolution seek range (default 0-1000).

    Usage:
        slider_val = chunk_to_slider(5, total=50, maximum=1000)

    Args:
        index: Current chunk index.
        total: Total number of chunks in the document.
        maximum: Slider scale maximum (default 1000).

    Returns:
        Mapped slider position integer.
    """
    if total <= 1:
        return 0
    index = max(0, min(total - 1, index))
    return round(index / (total - 1) * maximum)


def slider_to_chunk(value: int, total: int, maximum: int = 1000) -> int:
    """
    Map a slider position back to a discrete paragraph chunk index.

    Purpose:
        Translates user seek scrub releases into the exact target chunk to resume reading from.

    Usage:
        chunk_idx = slider_to_chunk(500, total=50, maximum=1000)

    Args:
        value: Slider position value.
        total: Total number of document chunks.
        maximum: Slider scale maximum.

    Returns:
        Mapped chunk index (clamped between 0 and total - 1).
    """
    if total <= 1:
        return 0
    value = max(0, min(maximum, value))
    return round(value / maximum * (total - 1))


class SeekSlider(QSlider):
    """
    Enhanced horizontal slider with chapter tick marks, active section title tracking,
    and an animated walking goblin handle.

    Purpose:
        Displays the goblin marching along the progress track as playback progresses,
        alternating walking frames while maintaining a fixed static frame during manual dragging,
        with a golden play-button progress bar that only appears when progress > 0%.
    """

    def __init__(self, parent=None) -> None:
        """
        Initialize the SeekSlider with a 0-1000 horizontal range and load goblin walking frames.

        Args:
            parent: Optional parent QWidget.
        """
        super().__init__(Qt.Horizontal, parent)
        self.setObjectName("seek_slider")
        self.setRange(0, 1000)
        self.setValue(0)
        self.setMinimumHeight(40)  # Enough room for the 28px goblin sprite above the groove
        self.setMouseTracking(True)
        self._sections: list[tuple[float, str]] = []
        self._walk_frame: int = 0
        self._walk_timer = QTimer(self)
        self._walk_timer.setInterval(1000)  # Alternates every 1 second while playing
        self._walk_timer.timeout.connect(self._on_walk_timer_tick)

        self._target_value: float = 0.0
        self._smooth_timer = QTimer(self)
        self._smooth_timer.setInterval(30)  # ~33 fps smooth interpolation
        self._smooth_timer.timeout.connect(self._on_smooth_timer_tick)

        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(1000)  # Shows tooltip after leaving mouse stationary for 1s
        self._hover_timer.timeout.connect(self._show_hover_tooltip)
        self._last_hover_pos_x: float = 0.0
        self._last_hover_global_pos = None

        p1 = _find_svg_icon("goblin_walk_1.svg")
        p2 = _find_svg_icon("goblin_walk_2.svg")
        self._renderer_walk_1 = QSvgRenderer(str(p1)) if p1 else None
        self._renderer_walk_2 = QSvgRenderer(str(p2)) if p2 else None

    def _on_walk_timer_tick(self) -> None:
        """Advance walking frame every second while playing."""
        if not self.isSliderDown():
            self._walk_frame = 1 - self._walk_frame
            self.update()

    def _on_smooth_timer_tick(self) -> None:
        """Gradually interpolate slider value toward target position for smooth progression."""
        if self.isSliderDown():
            self._smooth_timer.stop()
            return
        curr = float(self.value())
        diff = self._target_value - curr
        if abs(diff) <= 1.0:
            self.setValue(round(self._target_value))
            self._smooth_timer.stop()
            return
        step = diff * 0.25
        if abs(step) < 1.0:
            step = 1.0 if diff > 0 else -1.0
        new_val = curr + step
        if (diff > 0 and new_val >= self._target_value) or (diff < 0 and new_val <= self._target_value):
            self.setValue(round(self._target_value))
            self._smooth_timer.stop()
        else:
            self.setValue(round(new_val))

    def set_smooth_value(self, target_val: float) -> None:
        """
        Smoothly transition the slider position toward the target value without teleporting.

        Purpose:
            Provides fluid, organic slider and goblin movement during active speech playback.
        """
        if self.isSliderDown():
            return
        target_val = max(0.0, min(float(self.maximum()), float(target_val)))
        self._target_value = target_val
        curr = float(self.value())
        if abs(curr - target_val) < 1.0:
            self.setValue(round(target_val))
            return
        if not self._smooth_timer.isActive():
            self._smooth_timer.start()

    def start_walking(self, interval_ms: int = 1000) -> None:
        """
        Start alternating the goblin walking animation on a steady timer.

        Args:
            interval_ms: Animation step interval in milliseconds (default 1000ms / 1 second).
        """
        self._walk_timer.setInterval(interval_ms)
        if not self._walk_timer.isActive():
            self._walk_timer.start()

    def stop_walking(self) -> None:
        """Stop walking animation and reset goblin to resting static frame."""
        if self._walk_timer.isActive():
            self._walk_timer.stop()
        if self._smooth_timer.isActive():
            self._smooth_timer.stop()
        self.reset_walk()

    def step_walk(self) -> None:
        """Advance one walking step."""
        self._on_walk_timer_tick()

    def reset_walk(self) -> None:
        """
        Reset to static standing frame (frame 1).
        Used during manual user dragging / scrubbing or when stopped.
        """
        self._walk_frame = 0
        self.update()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self._hover_timer.stop()
        QToolTip.hideText()
        if self._smooth_timer.isActive():
            self._smooth_timer.stop()
        self.reset_walk()

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        if event.buttons() & Qt.LeftButton:
            if self._smooth_timer.isActive():
                self._smooth_timer.stop()
            self.reset_walk()
            self._hover_timer.stop()
            QToolTip.hideText()
            return
        QToolTip.hideText()
        self._last_hover_pos_x = event.position().x()
        self._last_hover_global_pos = event.globalPosition().toPoint()
        self._hover_timer.start(1000)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover_timer.stop()
        QToolTip.hideText()

    def _show_hover_tooltip(self) -> None:
        """Display interactive progress tooltip showing percentage and truncated chapter/section title after 1s hover."""
        if self._last_hover_global_pos is None:
            return
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, self
        )
        gw = groove.width()
        if gw <= 0:
            return

        frac = max(0.0, min(1.0, (self._last_hover_pos_x - groove.left()) / float(gw)))
        pct = int(round(frac * 100))
        slider_val = int(round(frac * self.maximum()))

        sec_title = self.section_at(slider_val)
        if sec_title:
            truncated = truncate_title(sec_title, max_chars=45)
            text = f"[{pct}%] {truncated}"
        else:
            text = f"[{pct}%]"

        QToolTip.showText(self._last_hover_global_pos, text, self)


    def set_sections(
        self,
        sections: list[tuple[int, str]],
        total: int,
        fractions: list[tuple[float, str]] | None = None,
    ) -> None:
        """
        Configure section milestones and normalize them to track fractions (0.0 to 1.0).

        Args:
            sections: List of (chunk_index, section_title) tuples.
            total: Total number of chunks in the document.
            fractions: Optional list of (normalized_fraction, section_title) tuples for
                       exact character-weighted timeline placement.
        """
        if fractions is not None:
            self._sections = [(min(1.0, max(0.0, f)), t) for f, t in fractions]
        elif total <= 1:
            self._sections = []
        else:
            self._sections = [(i / (total - 1), t) for i, t in sections if 0 <= i < total]
        self.update()

    def section_at(self, value: int) -> str | None:
        """
        Resolve the section title corresponding to a given slider position.

        Args:
            value: Integer slider position (0-1000).

        Returns:
            Current section title string, or None if no sections are defined.
        """
        if not self._sections:
            return None
        frac = value / self.maximum()
        best: str | None = None
        for f, title in self._sections:
            if f <= frac + 1e-9:
                best = title
            else:
                break
        return best

    def paintEvent(self, event) -> None:
        """
        Paint slider track, golden play-button progress bar (only when > 0%),
        chapter tick marks, and the animated walking goblin handle.

        Args:
            event: QPaintEvent from Qt.
        """
        super().paintEvent(event)

        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        groove = self.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, self
        )
        handle_rect = self.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self
        )

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        tokens = widget_tokens(self)

        # 1. Draw Golden Play-Button Progress Bar (ONLY when value > 0)
        # At 0%, nothing is drawn: only the empty groove and standing goblin are visible.
        val = self.value()
        max_val = self.maximum()
        if val > 0 and max_val > 0:
            gx = groove.left()
            gy = groove.top()
            gw = groove.width()
            gh = groove.height()

            fill_right = min(float(handle_rect.center().x()), float(gx + gw))
            fill_w = max(0.0, fill_right - gx)

            if fill_w > 1.0:
                prog_rect = QRectF(gx, gy, fill_w, gh)
                painter.setPen(QPen(qcolor(tokens["seekBorder"]), 0.8))
                painter.setBrush(QBrush(qgradient(tokens["seekFill"], prog_rect)))
                painter.drawRoundedRect(prog_rect, 3.0, 3.0)

        # 2. Draw chapter tick marks
        if self._sections:
            painter.setPen(QPen(qcolor(tokens["seekBorder"]), 2))
            top = groove.top() - 1
            bottom = groove.top() + 5
            for frac, _ in self._sections:
                x = groove.left() + frac * groove.width()
                painter.drawLine(int(x), top, int(x), bottom)

        # 3. Draw animated walking goblin handle
        frame = 0 if self.isSliderDown() else self._walk_frame
        renderer = self._renderer_walk_2 if (frame == 1 and self._renderer_walk_2) else self._renderer_walk_1

        if renderer and renderer.isValid():
            gw_sprite, gh_sprite = 28.0, 28.0
            cx = handle_rect.center().x()
            cy = handle_rect.center().y()
            target_rect = QRectF(cx - gw_sprite / 2.0, cy - gh_sprite / 2.0 - 2.0, gw_sprite, gh_sprite)
            renderer.render(painter, target_rect)

        painter.end()
