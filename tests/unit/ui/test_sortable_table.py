"""Tests for click-to-sort support in the Voice and Translation manager tables."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget

from readgoblin.ui.sortable_table import SortKeyItem, make_sortable, resort, size_sort_key, version_sort_key


@pytest.mark.parametrize(
    ("text", "expected"),
    [("63.2 MB", 63.2), ("~88 MB", 88.0), ("~285 MB", 285.0), ("1,5 MB", 1.5)],
)
def test_size_sort_key_reads_the_number(text, expected):
    assert size_sort_key(text) == expected


def test_size_without_a_number_sorts_last():
    assert size_sort_key("—") > size_sort_key("~285 MB")


def test_versions_compare_numerically_not_as_text():
    assert version_sort_key("1.10") > version_sort_key("1.9")
    assert version_sort_key("1.3") < version_sort_key("1.9")
    assert version_sort_key("—") > version_sort_key("1.9")


def _table(rows):
    table = QTableWidget(len(rows), 2)
    for row, (name, size) in enumerate(rows):
        table.setItem(row, 0, SortKeyItem(name))
        table.setItem(row, 1, SortKeyItem(size, size_sort_key(size)))
    make_sortable(table)
    return table


def _column(table, col):
    return [table.item(r, col).text() for r in range(table.rowCount())]


def test_nothing_is_sorted_until_the_user_clicks(qapp):
    table = _table([("b", "9 MB"), ("A", "100 MB"), ("c", "20 MB")])
    assert _column(table, 0) == ["b", "A", "c"]


def test_sorting_by_text_ignores_case_and_by_size_is_numeric(qapp):
    table = _table([("b", "9 MB"), ("A", "100 MB"), ("c", "20 MB")])
    table.horizontalHeader().setSortIndicator(0, Qt.AscendingOrder)
    assert _column(table, 0) == ["A", "b", "c"]
    table.horizontalHeader().setSortIndicator(1, Qt.AscendingOrder)
    assert _column(table, 1) == ["9 MB", "20 MB", "100 MB"]  # text order would put 100 first
    table.horizontalHeader().setSortIndicator(1, Qt.DescendingOrder)
    assert _column(table, 1) == ["100 MB", "20 MB", "9 MB"]


def test_resort_reapplies_the_chosen_order_after_the_table_is_refilled(qapp):
    table = _table([("b", "9 MB"), ("A", "100 MB")])
    table.horizontalHeader().setSortIndicator(1, Qt.DescendingOrder)
    for row, (name, size) in enumerate([("x", "5 MB"), ("y", "50 MB")]):  # what _populate_* does
        table.setItem(row, 0, SortKeyItem(name))
        table.setItem(row, 1, SortKeyItem(size, size_sort_key(size)))
    assert _column(table, 1) == ["5 MB", "50 MB"]
    resort(table)
    assert _column(table, 1) == ["50 MB", "5 MB"]
