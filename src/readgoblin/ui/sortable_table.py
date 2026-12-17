"""Click-to-sort support for the tables of the Voice and Translation managers.

The dialogs rebuild their tables from scratch (after a download, an uninstall or a filter change)
and look rows up by content, never by position, so sorting is wired by hand instead of with
``QTableWidget.setSortingEnabled``: clicking a column header sorts that column, and
``resort`` re-applies the current order after a table has been refilled. Columns holding a cell
widget get an empty ``SortKeyItem`` underneath so they can be sorted by the widget's state.
"""

from __future__ import annotations

import re
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_DIGITS = re.compile(r"\d+")


def size_sort_key(text: object) -> float:
    """Numeric value of a size label ('63.2 MB', '~88 MB'); labels without a number sort last."""
    match = _NUMBER.search(str(text))
    return float(match.group().replace(",", ".")) if match else float("inf")


def version_sort_key(text: object) -> tuple[float, ...]:
    """Sort key of a dotted version ('1.9' > '1.10' is False); labels without a number sort last."""
    parts = _DIGITS.findall(str(text))
    return tuple(float(p) for p in parts) if parts else (float("inf"),)


class SortKeyItem(QTableWidgetItem):
    """Table item that sorts by an explicit key instead of its text (a number, a tuple, ...)."""

    def __init__(self, text: str = "", sort_key: Any = None) -> None:
        super().__init__(text)
        self._sort_key = str(text).casefold() if sort_key is None else sort_key

    def __lt__(self, other: QTableWidgetItem) -> bool:
        other_key = getattr(other, "_sort_key", None)
        if other_key is None:
            return super().__lt__(other)
        try:
            return bool(self._sort_key < other_key)
        except TypeError:  # keys of different kinds: fall back to their text
            return str(self._sort_key) < str(other_key)


def make_sortable(table: QTableWidget) -> None:
    """Let a click on a column header sort the table by that column (ascending, then descending)."""
    header = table.horizontalHeader()
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    header.setSortIndicator(-1, Qt.AscendingOrder)  # no column is sorted until the user clicks
    header.sortIndicatorChanged.connect(lambda column, order: _sort(table, column, order))


def resort(table: QTableWidget) -> None:
    """Re-apply the order the user chose; call it after the table has been refilled."""
    header = table.horizontalHeader()
    _sort(table, header.sortIndicatorSection(), header.sortIndicatorOrder())


def _sort(table: QTableWidget, column: int, order: Qt.SortOrder) -> None:
    if 0 <= column < table.columnCount():
        table.model().sort(column, order)
