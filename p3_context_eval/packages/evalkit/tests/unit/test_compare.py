"""The rules for when two result tables match. These fail until compare.py is written."""

from datetime import date
from decimal import Decimal

import pytest

from evalkit.compare import cells_match, tables_match


@pytest.mark.parametrize(
    ("expected", "actual", "match"),
    [
        (11145.15, 11145.15, True),
        (11145.15, 11145.149, True),  # within 0.01
        (11145.15, 11145.17, False),
        (Decimal("11145.15"), 11145.15, True),  # Decimal and float are both numbers
        (3210, 3210.0, True),
        ("Energy ", "energy", True),  # text: trim and casefold
        ("energy", "retail", False),
        (date(2026, 3, 1), date(2026, 3, 1), True),
        (None, None, True),
        (None, 0, False),
        (True, 1, False),  # a bool is not a number here
        ("10", 10, False),  # text is not a number
    ],
)
def test_cells(expected, actual, match):
    assert cells_match(expected, actual) is match


def test_same_rows_in_another_order_match():
    expected = [("energy", 10.0), ("retail", 20.5)]
    assert tables_match(expected, [("retail", 20.5), ("energy", 10.0)])


def test_columns_in_another_order_match():
    assert tables_match([("energy", 10.0)], [(10.0, "energy")])


def test_extra_actual_columns_are_allowed():
    expected = [("Acme", 10.0), ("Brill", 20.0)]
    actual = [("C1", "Acme", 10.0), ("C2", "Brill", 20.0)]
    assert tables_match(expected, actual)


def test_a_missing_expected_column_does_not_match():
    assert not tables_match([("energy", 10.0)], [(10.0,)])


def test_a_different_row_count_does_not_match():
    assert not tables_match([("energy", 10.0)], [("energy", 10.0), ("retail", 20.5)])


def test_a_wrong_figure_does_not_match():
    expected = [("energy", 10.0), ("retail", 20.5)]
    assert not tables_match(expected, [("energy", 10.0), ("retail", 21.5)])


def test_figures_paired_with_the_wrong_labels_do_not_match():
    expected = [("energy", 10.0), ("retail", 20.5)]
    assert not tables_match(expected, [("energy", 20.5), ("retail", 10.0)])


def test_a_repeated_row_is_paired_only_once():
    assert not tables_match([("a", 1.0), ("a", 1.0)], [("a", 1.0), ("b", 2.0)])


def test_empty_tables_match():
    assert tables_match([], [])


def test_the_tolerance_can_be_changed():
    assert tables_match([(100.0,)], [(100.4,)], tolerance=0.5)
    assert not tables_match([(100.0,)], [(100.4,)])
