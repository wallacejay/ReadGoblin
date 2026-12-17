"""
UI controls widget definitions for ReadGoblin.

Provides the transport button with its Forge decorations: hanging triangular
ears on PREV / NEXT and four corner screws on PLAY / STOP. Every color comes
from the active theme tokens (theme_tokens.py).
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton

from readgoblin.ui.theme_tokens import qcolor, qgradient, widget_tokens

# Distance from the widget top to the button face (QSS margin-top of transport buttons).
BUTTON_TOP = 12.0
# Hanging ears: 13x12 triangles tilted +-18 degrees, centered 3 px above the button top.
EAR_W, EAR_H, EAR_ANGLE = 13.0, 12.0, 18.0
EAR_INSET = 17.0  # outer left/right edge to the ear box (2 px border + 15 px)
# Screws: 7 px heads, 9.5 px in from the outer corner of the button face.
SCREW_D = 7.0
SCREW_INSET = 9.5
SCREW_SLOTS = (35.0, 70.0, 55.0, 20.0)


class TransportSignButton(QPushButton):
    """
    Tactile transport button with custom decorations:
    - PREV and NEXT: hanging triangular signboard ears.
    - PLAY and STOP: bolted metal sign plate with 4 corner screws.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

    def _draw_hanging_ears(self, painter: QPainter, tokens: dict) -> None:
        """Draw the two tilted triangular ears above PREV / NEXT."""
        y_shift = 2.0 if self.isDown() else 0.0
        cy = BUTTON_TOP - 3.0 + y_shift
        fill = qcolor(tokens["earFill"])
        stroke = qcolor(tokens["earStroke"])
        tri = QPolygonF([
            QPointF(-EAR_W / 2, EAR_H / 2),
            QPointF(0.0, -EAR_H / 2),
            QPointF(EAR_W / 2, EAR_H / 2),
        ])
        for cx, angle in ((EAR_INSET + EAR_W / 2, -EAR_ANGLE),
                          (self.width() - EAR_INSET - EAR_W / 2, EAR_ANGLE)):
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(angle)
            painter.setPen(QPen(stroke, 1.0))
            painter.setBrush(QBrush(fill))
            painter.drawPolygon(tri)
            painter.restore()

    def _draw_screws(self, painter: QPainter, tokens: dict) -> None:
        """Draw 4 corner screws on PLAY / STOP (radial head, diagonal slot)."""
        is_play = self.objectName() == "btn_play_pause"
        head = tokens["screwPlay" if is_play else "screwStop"]
        rim = qcolor(tokens["playLo" if is_play else "stopLo"])
        slot_light = qcolor(tokens["playHi" if is_play else "stopHi"])
        slot_dark = rim

        y_shift = 2.0 if self.isDown() else 0.0
        r = SCREW_D / 2.0
        x_left = SCREW_INSET
        x_right = self.width() - SCREW_INSET
        y_top = BUTTON_TOP + SCREW_INSET + y_shift
        y_bot = self.height() - SCREW_INSET + y_shift

        corners = ((x_left, y_top), (x_right, y_top), (x_left, y_bot), (x_right, y_bot))
        for (cx, cy), angle_deg in zip(corners, SCREW_SLOTS, strict=True):
            rect = QRectF(cx - r, cy - r, SCREW_D, SCREW_D)
            painter.setPen(QPen(rim, 0.7))
            painter.setBrush(QBrush(qgradient(head, rect, radial=True)))
            painter.drawEllipse(rect)

            rad = math.radians(angle_deg)
            dx = math.cos(rad) * r * 0.75
            dy = math.sin(rad) * r * 0.75
            painter.setPen(QPen(slot_light, 0.6))
            painter.drawLine(QPointF(cx - dx - math.sin(rad) * 0.6, cy - dy + math.cos(rad) * 0.6),
                             QPointF(cx + dx - math.sin(rad) * 0.6, cy + dy + math.cos(rad) * 0.6))
            painter.setPen(QPen(slot_dark, 1.0))
            painter.drawLine(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)

        name = self.objectName()
        if name not in ("btn_prev", "btn_next", "btn_play_pause", "btn_stop"):
            return
        tokens = widget_tokens(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        if name in ("btn_prev", "btn_next"):
            self._draw_hanging_ears(painter, tokens)
        else:
            self._draw_screws(painter, tokens)
        painter.end()


class _PlaceAbove(QObject):
    """Moves a combo's list above the field in its Show event, i.e. before the window is mapped."""

    def __init__(self, combo: QComboBox) -> None:
        super().__init__(combo)
        self._combo = combo

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Show and obj is self._combo.view().window():
            combo = self._combo
            top_left = combo.mapToGlobal(QPoint(0, 0))
            y = top_left.y() - obj.height()
            screen = combo.screen()
            # No room above (tiny screen): keep Qt's own placement so the list stays on screen.
            if screen is None or y >= screen.availableGeometry().top():
                obj.move(top_left.x(), y)
        return False


class UpwardComboBox(QComboBox):
    """Combo box whose list always opens above the field, whatever the window size.

    Qt opens the list below the field when the screen has room and above it when it does not,
    so the direction used to change when the window was maximized. The list is positioned in
    its Show event, before the window is mapped. Qt's combo scroll animation is skipped for this
    list: it draws a temporary window at Qt's own (below) placement, so the list would appear
    below first and then jump above.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.view().window().installEventFilter(_PlaceAbove(self))

    def showPopup(self) -> None:
        animated = QApplication.isEffectEnabled(Qt.UI_AnimateCombo)
        if animated:
            QApplication.setEffectEnabled(Qt.UI_AnimateCombo, False)
        try:
            super().showPopup()
        finally:
            if animated:
                QApplication.setEffectEnabled(Qt.UI_AnimateCombo, True)
