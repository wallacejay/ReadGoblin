"""Tests for the token-driven Forge stylesheet."""

from __future__ import annotations

import re
from itertools import pairwise

import pytest

from readgoblin.ui import theme_tokens as tt
from readgoblin.ui.theme import (
    PARAGRAPH_HIGHLIGHT_DARK,
    PARAGRAPH_HIGHLIGHT_LIGHT,
    get_theme_stylesheet,
)


def _selectors(qss: str) -> set[str]:
    qss = re.sub(r"/\*.*?\*/", "", qss, flags=re.DOTALL)
    return {" ".join(p.split()) for m in re.finditer(r"([^{}]+)\{", qss) for p in m.group(1).split(",")}


def test_dark_and_light_tokens_have_same_keys():
    assert set(tt.DARK) == set(tt.LIGHT)


@pytest.mark.parametrize("is_dark", [True, False])
def test_stylesheet_is_fully_substituted(qapp, is_dark):
    qss = get_theme_stylesheet(is_dark)
    assert "${" not in qss and "$" not in qss
    assert qss.count("{") == qss.count("}")


def test_both_themes_share_every_rule(qapp):
    assert _selectors(get_theme_stylesheet(True)) == _selectors(get_theme_stylesheet(False))


def test_stylesheet_colors_come_only_from_tokens(qapp):
    allowed: set[str] = set()
    for table in (tt.DARK, tt.LIGHT):
        for value in table.values():
            allowed |= {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", str(value))}
    for is_dark in (True, False):
        used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b", get_theme_stylesheet(is_dark))}
        assert used <= allowed, sorted(used - allowed)


def test_forge_specific_rules_present(qapp):
    sels = _selectors(get_theme_stylesheet(True))
    for sel in ("QToolTip", "QMenu", "QFrame#header_deck", "QFrame#controls_deck",
                "QLabel#lcd_display", "QSlider::handle:horizontal"):
        assert sel in sels, sel


def test_paragraph_highlight_comes_from_tokens():
    assert PARAGRAPH_HIGHLIGHT_DARK == tt.qcolor(tt.DARK["paraHl"])
    assert PARAGRAPH_HIGHLIGHT_LIGHT == tt.qcolor(tt.LIGHT["paraHl"])
    assert PARAGRAPH_HIGHLIGHT_DARK.alpha() == round(0.10 * 255)


def test_qcolor_and_qss_helpers():
    assert tt.qcolor("rgba(57,255,20,0.7)").getRgb() == (57, 255, 20, round(0.7 * 255))
    grad = tt.qss(tt.DARK["playBg"])
    assert grad.startswith("qlineargradient(") and "stop:0.45 #b8892a" in grad
    assert tt.qss(tt.DARK["screwPlay"], radial=True).startswith("qradialgradient(")


def _luminance(color) -> float:
    def ch(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(color.red()) + 0.7152 * ch(color.green()) + 0.0722 * ch(color.blue())


def _gradient_at(stops, t: float):
    from PySide6.QtGui import QColor

    for (a, ca), (b, cb) in pairwise(stops):
        if a <= t <= b:
            f = (t - a) / (b - a)
            x, y = tt.qcolor(ca), tt.qcolor(cb)
            return QColor(*(round(p + (q - p) * f) for p, q in zip(x.getRgb()[:3], y.getRgb()[:3])))
    raise ValueError(t)


@pytest.mark.parametrize("table", [tt.DARK, tt.LIGHT], ids=["dark", "light"])
@pytest.mark.parametrize(
    ("bg", "fg"),
    [("prevBg", "prevText"), ("prevHoverBg", "prevText"), ("stopBg", "stopText"),
     ("stopHoverBg", "stopText"), ("playBg", "playText"), ("playHoverBg", "playText")],
)
def test_transport_text_meets_wcag_aa_over_text_band(table, bg, fg):
    """Button text sits in the middle half of the button: check 4.5:1 over that band."""
    text_l = _luminance(tt.qcolor(table[fg]))
    worst = min(
        (max(lb, text_l) + 0.05) / (min(lb, text_l) + 0.05)
        for lb in (_luminance(_gradient_at(table[bg], 0.25 + 0.5 * i / 50)) for i in range(51))
    )
    assert worst >= 4.5, f"{bg}/{fg}: {worst:.2f}:1"
