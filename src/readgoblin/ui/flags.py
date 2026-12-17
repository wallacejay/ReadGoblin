"""Small country flags for the Voice Manager, drawn with QPainter.

The flags are simplified (no coats of arms) and painted in code, so the application needs no image
assets, no SVG module and no third-party flag set. Only the countries the voice catalog uses are
drawn; any other country gets no icon and the table cell simply shows its text.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from readgoblin.ui.theme_tokens import FLAG_COLORS

FLAG_WIDTH = 18
FLAG_HEIGHT = 12
_SCALE = 3  # drawn at 3x and shown at device-pixel ratio 3, so the flag stays sharp on any screen

_W, _H = float(FLAG_WIDTH), float(FLAG_HEIGHT)


def voice_country(voice_id: str) -> str:
    """Country code of a voice id ('es_MX-ald-medium' -> 'MX'); '' when the id has no locale."""
    locale = voice_id.split("-", 1)[0]
    if "_" not in locale:
        return ""
    return locale.split("_", 1)[1].upper()


def _fill(p: QPainter, x: float, y: float, w: float, h: float, color: str) -> None:
    p.fillRect(QRectF(x, y, w, h), QColor(color))


def _vertical(p: QPainter, colors: tuple[str, ...], weights: tuple[float, ...] | None = None) -> None:
    weights = weights or tuple(1.0 for _ in colors)
    total, x = sum(weights), 0.0
    for color, weight in zip(colors, weights, strict=True):
        w = _W * weight / total
        _fill(p, x, 0, w + 0.3, _H, color)
        x += w


def _horizontal(p: QPainter, colors: tuple[str, ...], weights: tuple[float, ...] | None = None) -> None:
    weights = weights or tuple(1.0 for _ in colors)
    total, y = sum(weights), 0.0
    for color, weight in zip(colors, weights, strict=True):
        h = _H * weight / total
        _fill(p, 0, y, _W, h + 0.3, color)
        y += h


def _disc(p: QPainter, cx: float, cy: float, r: float, color: str) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor(color)))
    p.drawEllipse(QPointF(cx, cy), r, r)


def _france(p: QPainter) -> None:
    _vertical(p, (FLAG_COLORS["france_blue"], FLAG_COLORS["white"], FLAG_COLORS["france_red"]))


def _germany(p: QPainter) -> None:
    _horizontal(p, (FLAG_COLORS["germany_black"], FLAG_COLORS["germany_red"], FLAG_COLORS["germany_gold"]))


def _italy(p: QPainter) -> None:
    _vertical(p, (FLAG_COLORS["italy_green"], FLAG_COLORS["white"], FLAG_COLORS["italy_red"]))


def _spain(p: QPainter) -> None:
    _horizontal(p, (FLAG_COLORS["spain_red"], FLAG_COLORS["spain_yellow"], FLAG_COLORS["spain_red"]), (1, 2, 1))


def _mexico(p: QPainter) -> None:
    _vertical(p, (FLAG_COLORS["mexico_green"], FLAG_COLORS["white"], FLAG_COLORS["mexico_red"]))
    _disc(p, _W / 2, _H / 2, 1.5, FLAG_COLORS["mexico_emblem"])


def _argentina(p: QPainter) -> None:
    _horizontal(p, (FLAG_COLORS["argentina_blue"], FLAG_COLORS["white"], FLAG_COLORS["argentina_blue"]))
    _disc(p, _W / 2, _H / 2, 1.5, FLAG_COLORS["argentina_sun"])


def _portugal(p: QPainter) -> None:
    _vertical(p, (FLAG_COLORS["portugal_green"], FLAG_COLORS["portugal_red"]), (2, 3))
    _disc(p, _W * 0.4, _H / 2, 2.2, FLAG_COLORS["portugal_yellow"])


def _brazil(p: QPainter) -> None:
    _fill(p, 0, 0, _W, _H, FLAG_COLORS["brazil_green"])
    diamond = QPolygonF([QPointF(_W / 2, 0.9), QPointF(_W - 1.2, _H / 2), QPointF(_W / 2, _H - 0.9), QPointF(1.2, _H / 2)])
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor(FLAG_COLORS["brazil_yellow"])))
    p.drawPolygon(diamond)
    _disc(p, _W / 2, _H / 2, 2.6, FLAG_COLORS["brazil_blue"])


def _united_states(p: QPainter) -> None:
    stripe = _H / 13
    for i in range(13):
        _fill(p, 0, i * stripe, _W, stripe + 0.2, FLAG_COLORS["us_red"] if i % 2 == 0 else FLAG_COLORS["white"])
    _fill(p, 0, 0, _W * 0.42, stripe * 7, FLAG_COLORS["us_blue"])
    for row in range(3):
        for col in range(4):
            _disc(p, 1.3 + col * 1.5 + (0.7 if row % 2 else 0), 1.2 + row * 1.7, 0.35, FLAG_COLORS["white"])


def _united_kingdom(p: QPainter) -> None:
    _fill(p, 0, 0, _W, _H, FLAG_COLORS["uk_blue"])
    for width, color in ((2.6, FLAG_COLORS["white"]), (1.1, FLAG_COLORS["uk_red"])):
        p.setPen(QPen(QColor(color), width))
        p.drawLine(QPointF(0, 0), QPointF(_W, _H))
        p.drawLine(QPointF(0, _H), QPointF(_W, 0))
    _fill(p, 0, _H / 2 - 1.8, _W, 3.6, FLAG_COLORS["white"])
    _fill(p, _W / 2 - 1.8, 0, 3.6, _H, FLAG_COLORS["white"])
    _fill(p, 0, _H / 2 - 1.0, _W, 2.0, FLAG_COLORS["uk_red"])
    _fill(p, _W / 2 - 1.0, 0, 2.0, _H, FLAG_COLORS["uk_red"])


_PAINTERS: dict[str, Callable[[QPainter], None]] = {
    "US": _united_states,
    "GB": _united_kingdom,
    "FR": _france,
    "DE": _germany,
    "IT": _italy,
    "ES": _spain,
    "MX": _mexico,
    "AR": _argentina,
    "PT": _portugal,
    "BR": _brazil,
}

_CACHE: dict[str, QIcon] = {}


class FlagRightDelegate(QStyledItemDelegate):
    """Paints a cell's text and its icon (the flag) as one centered block, the flag after the text.

    Qt's own "icon on the right" puts the icon at the cell's edge and centers the text in what is
    left, which separates them in a wide column. Cells without an icon are painted as usual.
    """

    GAP = 6  # pixels between the text and the flag

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        # PySide returns option members by reference: copy the icon before the option is emptied below.
        icon, text = QIcon(opt.icon), opt.text
        if icon.isNull():
            super().paint(painter, option, index)
            return

        # Background, selection and focus are drawn by the style with an empty cell...
        opt.text = ""
        opt.icon = QIcon()
        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        # ...and the text + flag block is placed by hand.
        size = opt.decorationSize if opt.decorationSize.isValid() else QSize(FLAG_WIDTH, FLAG_HEIGHT)
        text_width = opt.fontMetrics.horizontalAdvance(text)
        block = text_width + self.GAP + size.width()
        rect = opt.rect
        x = rect.x() + max(4, (rect.width() - block) // 2)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text

        painter.save()
        painter.setFont(opt.font)
        painter.setPen(opt.palette.color(role))
        painter.drawText(
            QRect(x, rect.y(), text_width, rect.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            text,
        )
        icon.paint(
            painter,
            QRect(x + text_width + self.GAP, rect.y() + (rect.height() - size.height()) // 2, size.width(), size.height()),
        )
        painter.restore()


def flag_icon(country: str) -> QIcon | None:
    """Icon with the flag of ``country`` ('MX', 'gb', ...), or None when it is not drawn here."""
    code = (country or "").strip().upper()
    paint = _PAINTERS.get(code)
    if paint is None:
        return None
    cached = _CACHE.get(code)
    if cached is not None:
        return cached

    pixmap = QPixmap(FLAG_WIDTH * _SCALE, FLAG_HEIGHT * _SCALE)
    pixmap.setDevicePixelRatio(_SCALE)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setClipRect(QRectF(0, 0, _W, _H))
    paint(painter)
    painter.setClipping(False)
    painter.setPen(QPen(QColor(0, 0, 0, 90), 0.8))  # thin outline so white stripes stay visible
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(QRectF(0.4, 0.4, _W - 0.8, _H - 0.8))
    painter.end()

    icon = QIcon(pixmap)
    _CACHE[code] = icon
    return icon
