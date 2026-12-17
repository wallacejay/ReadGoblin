"""Tests for the painted country flags of the Voice Manager."""

import pytest
from PySide6.QtWidgets import QStyleOptionViewItem, QTableWidget, QTableWidgetItem

from readgoblin.speech.voice_catalog import DEFAULT_VOICE_CATALOG
from readgoblin.ui.flags import FLAG_HEIGHT, FLAG_WIDTH, FlagRightDelegate, flag_icon, voice_country


@pytest.mark.parametrize(
    ("voice_id", "country"),
    [("es_MX-ald-medium", "MX"), ("en_GB-alan-low", "GB"), ("pt_BR-sherpa-cadu-medium", "BR"), ("custom", ""), ("", "")],
)
def test_voice_country_comes_from_the_locale_of_the_id(voice_id, country):
    assert voice_country(voice_id) == country


def test_every_country_of_the_catalog_has_a_flag(qapp):
    countries = {voice_country(v.id) for v in DEFAULT_VOICE_CATALOG}
    countries.discard("")
    assert countries, "the catalog should expose locales"
    assert [c for c in sorted(countries) if flag_icon(c) is None] == []


def test_flag_icon_is_drawn_cached_and_case_insensitive(qapp):
    icon = flag_icon("MX")
    assert icon is not None and not icon.isNull()
    assert flag_icon("mx") is icon  # same cached icon
    pixmap = icon.pixmap(FLAG_WIDTH, FLAG_HEIGHT)
    assert pixmap.width() >= FLAG_WIDTH and pixmap.height() >= FLAG_HEIGHT


def test_unknown_countries_have_no_flag(qapp):
    assert flag_icon("ZZ") is None
    assert flag_icon("") is None
    assert flag_icon(None) is None


def test_flag_delegate_keeps_text_and_flag_together_in_the_middle_of_a_wide_cell(qapp):
    from PySide6.QtCore import QRect, QSize
    from PySide6.QtGui import QColor, QImage, QPainter

    table = QTableWidget(1, 1)
    item = QTableWidgetItem("Español")
    item.setIcon(flag_icon("MX"))
    table.setItem(0, 0, item)
    index = table.model().index(0, 0)

    width = 300
    image = QImage(width, 24, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, width, 24)
    option.decorationSize = QSize(FLAG_WIDTH, FLAG_HEIGHT)
    painter = QPainter(image)
    FlagRightDelegate(table).paint(painter, option, index)
    painter.end()

    white = QColor("white").rgb()
    painted = [x for x in range(width) for y in range(24) if image.pixel(x, y) != white]
    assert painted, "nothing was painted"
    assert min(painted) > 60  # centered block, not stuck to the left edge
    assert max(painted) < width - 60  # and the flag is not stuck to the right edge either

    def is_green(x, y):  # the green stripe of the Mexican flag
        color = QColor(image.pixel(x, y))
        return color.green() > color.red() + 40 and color.green() > color.blue() + 20

    assert any(is_green(x, y) for x in range(width) for y in range(24)), "the flag itself was not painted"
