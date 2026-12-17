"""
Forge theme tokens: the single source of every UI color in ReadGoblin.

DARK and LIGHT have exactly the same keys. A token value is either:
    - a color string: "#rrggbb" or "rgba(r,g,b,a)" (a in 0..1), or
    - a gradient: a tuple of (stop, color) pairs, vertical top -> bottom
      (or radial for keys starting with "screw").

Helpers turn tokens into QSS fragments (qss) or Qt objects (qcolor,
qgradient) so stylesheets and paintEvent code never hard-code colors.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QGradient, QLinearGradient, QRadialGradient

Stops = tuple[tuple[float, str], ...]
Token = str | Stops

DARK: dict[str, Token] = {
    # Chassis and raised panels
    "chassisBg": ((0, "#2b332b"), (0.30, "#1e241e"), (0.75, "#171b17"), (1, "#121512")),
    "chassisHi": "#4a5c47",
    "chassisLo": "#050705",
    "panelBg": ((0, "#2a3229"), (0.45, "#1f251e"), (1, "#171b17")),
    "panelHi": "#4f5e4c",
    "panelLo": "#070907",
    # Header
    "brandText": "#e1ecd9",
    "brandAccent": "#39ff14",
    "openBg": ((0, "#2a3a25"), (1, "#162114")),
    "openHoverBg": ((0, "#34482e"), (1, "#1c2a19")),
    "openHi": "#4c6943",
    "openLo": "#080d07",
    "openText": "#39ff14",
    "docText": "#a9c2a1",
    "clearBg": ((0, "#3a1611"), (1, "#241008")),
    "clearHoverBg": ((0, "#4a1d16"), (1, "#2e140a")),
    "clearHi": "#7a3324",
    "clearLo": "#120402",
    "clearText": "#f2a493",
    # LCD and spectrum
    "lcdBg": "#071007",
    "lcdHi": "#050a05",
    "lcdLo": "#233120",
    "lcdText": "#39ff14",
    "lcdGlow": "rgba(57,255,20,0.7)",
    "eqBg": "#030703",
    "eqBorder": "#142411",
    "eqOff": "#0c1a0c",
    "eqLit": "#39ff14",
    "eqWarn": "#ffbe26",
    "eqPeak": "#ff3838",
    # Menu button and menus
    "menuBtnBg": ((0, "#253022"), (1, "#151c14")),
    "menuBtnHoverBg": ((0, "#2e3b2a"), (1, "#1a2219")),
    "menuBtnHi": "#41543b",
    "menuBtnLo": "#090d08",
    "menuBtnText": "#cfdecb",
    "gearFill": "#9cbf90",
    "menuBg": ((0, "#232b22"), (1, "#171c16")),
    "menuHi": "#4f5e4c",
    "menuLo": "#050705",
    "menuText": "#d4e2cf",
    "menuHoverBg": "#2f5a22",
    "menuHoverText": "#e8ffe0",
    "menuDim": "#88a882",
    "sepTop": "#0a0e0a",
    "sepBottom": "#384636",
    # Tabs and reading sheet
    "tabActiveBg": "#1b241a",
    "tabActiveHi": "#395036",
    "tabActiveLo": "#0b100a",
    "tabActiveText": "#86e268",
    "tabDot": "#39ff14",
    "tabInactiveText": "#8aa585",
    "tabHoverText": "#c5e8b8",
    "sheetColor": "#121612",
    "sheetBg": ((0, "#141914"), (1, "#0e120e")),
    "sheetDot": "#1e271e",
    "sheetHi": "#060806",
    "sheetLo": "#3d4a3a",
    "sheetText": "#d8d4c5",
    "sheetSelBg": "#2f5a22",
    "sheetSelText": "#e8ffe0",
    "paraHl": "rgba(57,255,20,0.10)",
    "paraText": "#e6f2df",
    # Controls deck
    "label": "#799e70",
    "grooveBg": ((0, "#080c08"), (1, "#151c14")),
    "grooveHi": "#060906",
    "grooveLo": "#283327",
    "seekFill": ((0, "#f0d878"), (0.45, "#d4af37"), (1, "#9c7a1e")),
    "seekBorder": "#574212",
    "fill": "rgba(57,255,20,0.6)",
    "knobBg": ((0, "#6c7c67"), (0.45, "#3d4a3a"), (0.85, "#252e23"), (1, "#151a14")),
    "knobHi": "#9db596",
    "knobLo": "#060906",
    "selectBg": ((0, "#182017"), (1, "#0e130d")),
    "selectHi": "#060906",
    "selectLo": "#324330",
    "selectText": "#39ff14",
    "selectArrow": "#799e70",
    # Transport buttons
    "prevBg": ((0, "#74b354"), (0.45, "#5a983c"), (0.85, "#4a8530"), (1, "#2f561c")),
    "prevHoverBg": ((0, "#80c060"), (0.45, "#64a445"), (0.85, "#529037"), (1, "#355f20")),
    "prevHi": "#a6dd84",
    "prevLo": "#0f2207",
    "prevText": "#000000",
    "earFill": "#4a8530",
    "earStroke": "#8fd06a",
    "playBg": ((0, "#d4a43c"), (0.45, "#b8892a"), (0.85, "#a07418"), (1, "#5c3f08")),
    "playHoverBg": ((0, "#dcae48"), (0.45, "#c29332"), (0.85, "#aa7e1f"), (1, "#64460b")),
    "playHi": "#fedb79",
    "playLo": "#211501",
    "playText": "#1a1102",
    "screwPlay": ((0, "#8c6a28"), (0.75, "#4a3411"), (1, "#1a1205")),
    "stopBg": ((0, "#e4886b"), (0.45, "#d26648"), (0.85, "#bb5234"), (1, "#7a2a15")),
    "stopHoverBg": ((0, "#ec9478"), (0.45, "#da7052"), (0.85, "#c45b3c"), (1, "#843018")),
    "stopHi": "#ffb29a",
    "stopLo": "#2a0802",
    "stopText": "#000000",
    "screwStop": ((0, "#8f3b25"), (0.75, "#47190d"), (1, "#170703")),
    # Dialogs, tables, generic widgets
    "text": "#d4e2cf",
    "textDim": "#88a882",
    "accentText": "#86e268",
    "warnText": "#ffbe26",
    "errorText": "#ff7a66",
    "okText": "#39ff14",
    "disabledBg": "#1a2019",
    "disabledText": "#4f5e4c",
    "disabledBorder": "#2a3328",
    "tableBg": "#0e120e",
    "tableGrid": "#1e271e",
    "headerText": "#86e268",
    "scrollBg": "#0b0f0b",
    "scrollHandle": ((0, "#3d4a3a"), (1, "#252e23")),
    "scrollHandleHover": "#4f5e4c",
    "checkBg": "#0e130d",
    "checkBorder": "#324330",
    "infoBg": "rgba(57,255,20,0.06)",
    "infoBorder": "#2f4a2a",
    "infoText": "#c0deb0",
    "tooltipBg": "#071007",
    "tooltipText": "#39ff14",
    "tooltipBorder": "#233120",
    "shadow": "rgba(0,0,0,0.55)",
    # Semantic roles for dialogs (status text, notices, links, danger buttons)
    "linkText": "#7cfc00",
    "linkHover": "#9eff33",
    "linkInfo": "#70c5ff",
    "okBg": "rgba(124,252,0,0.12)",
    "okBorder": "#2e4318",
    "warnBg": "rgba(245,158,11,0.12)",
    "warnBorder": "rgba(245,158,11,0.3)",
    "errBg": "rgba(255,60,60,0.12)",
    "errBorder": "#772222",
    "errHoverBg": "#d32f2f",
    "errHoverBorder": "#ff4444",
    "errHoverText": "#ffffff",
    "errPressBg": "#9a0007",
    "noteBg": "rgba(80,180,255,0.12)",
    "noteBorder": "#1a3a5a",
    "neutralBg": "rgba(255,255,255,0.05)",
    "neutralBorder": "#444444",
    "cardBg": "#051005",
    "cardBorder": "#2e4318",
    "optionBorder": "#2e4318",  # option cards (export window)
    "optionSelectedBorder": "#39ff14",
    # Search highlights in the reading views
    "searchHit": "rgba(220,175,45,0.37)",
    "searchActive": "rgba(245,158,11,0.9)",
    "searchActiveText": "#000000",
}

LIGHT: dict[str, Token] = {
    "chassisBg": ((0, "#d2dacb"), (0.35, "#b8c1b0"), (0.70, "#aab4a2"), (1, "#9ca694")),
    "chassisHi": "#eef4eb",
    "chassisLo": "#3f473a",
    "panelBg": ((0, "#d2dacb"), (0.35, "#b8c1b0"), (0.70, "#aab4a2"), (1, "#9ca694")),
    "panelHi": "#f0f5ec",
    "panelLo": "#4f5a49",
    "brandText": "#26351d",
    "brandAccent": "#3f6b22",
    "openBg": ((0, "#6e9b46"), (1, "#406822")),
    "openHoverBg": ((0, "#7cab52"), (1, "#4a7627")),
    "openHi": "#a7dd7a",
    "openLo": "#1f3b0e",
    "openText": "#f7fff0",
    "docText": "#2c3a26",
    "clearBg": ((0, "#f3d6cb"), (1, "#e2b5a5")),
    "clearHoverBg": ((0, "#f7e0d7"), (1, "#e9c0b1")),
    "clearHi": "#fff0ea",
    "clearLo": "#70210b",
    "clearText": "#5a1606",
    "lcdBg": "#111b0e",
    "lcdHi": "#2b3327",
    "lcdLo": "#4d5746",
    "lcdText": "#38ef1b",
    "lcdGlow": "rgba(56,239,27,0.7)",
    "eqBg": "#0a1008",
    "eqBorder": "#23351d",
    "eqOff": "#173310",
    "eqLit": "#3aff1a",
    "eqWarn": "#e2f22b",
    "eqPeak": "#ff471a",
    "menuBtnBg": ((0, "#879b7b"), (1, "#596950")),
    "menuBtnHoverBg": ((0, "#93a887"), (1, "#64755a")),
    "menuBtnHi": "#b5cbb2",
    "menuBtnLo": "#2b3327",
    "menuBtnText": "#f2f7ef",
    "gearFill": "#f2f7ef",
    "menuBg": ((0, "#e4ebe0"), (1, "#c9d2c1")),
    "menuHi": "#f6fbf3",
    "menuLo": "#4f5a49",
    "menuText": "#1b2417",
    "menuHoverBg": "#588533",
    "menuHoverText": "#f7fff0",
    "menuDim": "#46543f",
    "sepTop": "#8c9782",
    "sepBottom": "#f0f5ec",
    "tabActiveBg": "#d7decb",
    "tabActiveHi": "#f7fcf2",
    "tabActiveLo": "#5b6653",
    "tabActiveText": "#24331a",
    "tabDot": "#52872e",
    "tabInactiveText": "#3a4634",
    "tabHoverText": "#1b2417",
    "sheetColor": "#f4f1ea",
    "sheetBg": ((0, "#f7f5ef"), (1, "#eee9dc")),
    "sheetDot": "#ebdcb8",
    "sheetHi": "#586350",
    "sheetLo": "#ecf3e8",
    "sheetText": "#2a2d26",
    "sheetSelBg": "#588533",
    "sheetSelText": "#f7fff0",
    "paraHl": "rgba(93,139,55,0.18)",
    "paraText": "#1e2b14",
    "label": "#26351d",
    "grooveBg": ((0, "#283025"), (1, "#465140")),
    "grooveHi": "#363d32",
    "grooveLo": "#d5dec2",
    "seekFill": ((0, "#f5e199"), (0.45, "#d4af37"), (1, "#b8912a")),
    "seekBorder": "#7a5f18",
    "fill": "#7fbf4a",
    "knobBg": ((0, "#ede7c9"), (0.40, "#c4b077"), (0.80, "#9e894c"), (1, "#615124")),
    "knobHi": "#fffdf5",
    "knobLo": "#28200a",
    "selectBg": ((0, "#f5f8f2"), (1, "#d8e2d2")),
    "selectHi": "#3c4537",
    "selectLo": "#f6fbf3",
    "selectText": "#1b2417",
    "selectArrow": "#46543f",
    "prevBg": ((0, "#8cbf62"), (0.45, "#74ab4c"), (0.85, "#64993f"), (1, "#3d6a1f")),
    "prevHoverBg": ((0, "#98c96e"), (0.45, "#80b657"), (0.85, "#6fa449"), (1, "#457425")),
    "prevHi": "#c8eea8",
    "prevLo": "#1a3208",
    "prevText": "#0d1a05",
    "earFill": "#74ab4c",
    "earStroke": "#b0e286",
    "playBg": ((0, "#eed27b"), (0.45, "#c99e32"), (0.85, "#a67c1c"), (1, "#88620e")),
    "playHoverBg": ((0, "#f5dc8c"), (0.45, "#d4aa3c"), (0.85, "#b18622"), (1, "#936b12")),
    "playHi": "#fff2ba",
    "playLo": "#4b3605",
    "playText": "#261a02",
    "screwPlay": ((0, "#e1c888"), (0.70, "#87692e"), (1, "#463412")),
    "stopBg": ((0, "#ec9c80"), (0.45, "#e28264"), (0.85, "#d26c4d"), (1, "#8a2f14")),
    "stopHoverBg": ((0, "#f2a88d"), (0.45, "#e88c6f"), (0.85, "#d97657"), (1, "#943518")),
    "stopHi": "#ffc4ad",
    "stopLo": "#400f02",
    "stopText": "#200500",
    "screwStop": ((0, "#d99175"), (0.70, "#8a3f28"), (1, "#40180c")),
    "text": "#1b2417",
    "textDim": "#46543f",
    "accentText": "#2f5a17",
    "warnText": "#7a5200",
    "errorText": "#a3260d",
    "okText": "#2f6b12",
    "disabledBg": "#c3cbbb",
    "disabledText": "#7d8876",
    "disabledBorder": "#9aa592",
    "tableBg": "#f7f5ef",
    "tableGrid": "#d8d2c0",
    "headerText": "#24331a",
    "scrollBg": "#d7decb",
    "scrollHandle": ((0, "#c4b077"), (1, "#9e894c")),
    "scrollHandleHover": "#b8a062",
    "checkBg": "#f5f8f2",
    "checkBorder": "#3c4537",
    "infoBg": "rgba(93,139,55,0.12)",
    "infoBorder": "#9db08f",
    "infoText": "#26351d",
    "tooltipBg": "#111b0e",
    "tooltipText": "#38ef1b",
    "tooltipBorder": "#4d5746",
    "shadow": "rgba(35,60,25,0.35)",
    # Semantic roles for dialogs (status text, notices, links, danger buttons)
    "linkText": "#1a5e0b",
    "linkHover": "#267e10",
    "linkInfo": "#0a5a99",
    "okBg": "rgba(22,101,52,0.10)",
    "okBorder": "rgba(22,101,52,0.35)",
    "warnBg": "rgba(180,83,9,0.10)",
    "warnBorder": "rgba(180,83,9,0.35)",
    "errBg": "rgba(198,40,40,0.10)",
    "errBorder": "rgba(163,38,13,0.45)",
    "errHoverBg": "#c62828",
    "errHoverBorder": "#8e1c1c",
    "errHoverText": "#ffffff",
    "errPressBg": "#8e1c1c",
    "noteBg": "rgba(10,90,153,0.10)",
    "noteBorder": "rgba(10,90,153,0.35)",
    "neutralBg": "rgba(0,0,0,0.04)",
    "neutralBorder": "#b8c2b0",
    "cardBg": "#eef2e4",
    "cardBorder": "#9db08f",
    "optionBorder": "#7d8f71",
    "optionSelectedBorder": "#3f6b22",
    # Search highlights in the reading views
    "searchHit": "rgba(255,235,59,0.55)",
    "searchActive": "rgba(255,152,0,0.9)",
    "searchActiveText": "#ffffff",
}

# National flag colors for the Voice Manager flags (ui/flags.py). They are not part of DARK/LIGHT
# because a flag looks the same in both themes.
FLAG_COLORS: dict[str, str] = {
    "france_blue": "#0055A4",
    "white": "#FFFFFF",
    "france_red": "#EF4135",
    "germany_black": "#000000",
    "germany_red": "#DD0000",
    "germany_gold": "#FFCE00",
    "italy_green": "#009246",
    "italy_red": "#CE2B37",
    "spain_red": "#AA151B",
    "spain_yellow": "#F1BF00",
    "mexico_green": "#006847",
    "mexico_red": "#CE1126",
    "mexico_emblem": "#8C6A2F",
    "argentina_blue": "#74ACDF",
    "argentina_sun": "#F6B40E",
    "portugal_green": "#006600",
    "portugal_red": "#FF0000",
    "portugal_yellow": "#FFE000",
    "brazil_green": "#009C3B",
    "brazil_yellow": "#FFDF00",
    "brazil_blue": "#002776",
    "us_red": "#B22234",
    "us_blue": "#3C3B6E",
    "uk_blue": "#012169",
    "uk_red": "#C8102E",
}

_RGBA = re.compile(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)")


def get_tokens(is_dark: bool) -> dict[str, Token]:
    """Return the token dictionary for the requested theme."""
    return DARK if is_dark else LIGHT


def is_gradient(value: Token) -> bool:
    return isinstance(value, tuple)


def qcolor(value: Token) -> QColor:
    """Convert a color token (or the first stop of a gradient) to QColor."""
    if isinstance(value, tuple):
        value = value[0][1]
    m = _RGBA.fullmatch(value.strip())
    if m:
        r, g, b, a = m.groups()
        return QColor(int(r), int(g), int(b), round(float(a) * 255))
    return QColor(value)


def qss(value: Token, radial: bool = False) -> str:
    """Convert a token to a QSS color or gradient expression."""
    if not isinstance(value, tuple):
        return value
    stops = ", ".join(f"stop:{s:g} {c}" for s, c in value)
    if radial:
        return f"qradialgradient(cx:0.35, cy:0.35, radius:0.6, fx:0.35, fy:0.35, {stops})"
    return f"qlineargradient(x1:0, y1:0, x2:0, y2:1, {stops})"


def qgradient(value: Token, rect: QRectF, radial: bool = False) -> QGradient | QColor:
    """Build a Qt gradient (vertical, or radial at 35%/35%) covering rect."""
    if not isinstance(value, tuple):
        return qcolor(value)
    if radial:
        c = QPointF(rect.left() + rect.width() * 0.35, rect.top() + rect.height() * 0.35)
        g: QGradient = QRadialGradient(c, max(rect.width(), rect.height()) * 0.6, c)
    else:
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for s, col in value:
        g.setColorAt(s, qcolor(col))
    return g


def widget_tokens(widget) -> dict[str, Token]:
    """Return the tokens of the theme active for the widget's top-level window."""
    win = widget.window() if widget is not None else None
    return get_tokens(bool(getattr(win, "is_dark_theme", True)))
