"""Does an actual result table match the expected one?

Rules (agreed in the step 1 plan):
- Rows are compared as a set: order is ignored, the row count must be equal.
- Column names are ignored. Every expected column must match one actual column; extra actual
  columns are allowed (an id next to a name, say).
- Numbers match within the tolerance (absolute). Text matches after casefold and trim.
"""

from __future__ import annotations

from decimal import Decimal
from itertools import permutations

from evalkit.cases import Cell, Table

DEFAULT_TOLERANCE = 0.01


def _is_number(value: Cell) -> bool:
    # bool is a subclass of int, so True would otherwise count as the number 1.
    return isinstance(value, int | float | Decimal) and not isinstance(value, bool)


def cells_match(expected: Cell, actual: Cell, tolerance: float = DEFAULT_TOLERANCE) -> bool:
    """Compare two cells."""
    if _is_number(expected) and _is_number(actual):
        return abs(float(expected) - float(actual)) <= tolerance
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().casefold() == actual.strip().casefold()
    if _is_number(expected) or _is_number(actual):
        return False  # a number against anything else; stops True == 1 passing
    return expected == actual


def _rows_pair_up(expected: Table, actual: Table, tolerance: float) -> bool:
    """True if every expected row matches a different actual row (first fit)."""
    used = [False] * len(actual)
    for expected_row in expected:
        for index, actual_row in enumerate(actual):
            if not used[index] and all(
                cells_match(e, a, tolerance) for e, a in zip(expected_row, actual_row, strict=True)
            ):
                used[index] = True
                break
        else:
            return False
    return True


def tables_match(expected: Table, actual: Table, tolerance: float = DEFAULT_TOLERANCE) -> bool:
    """True if ``actual`` holds the same rows as ``expected``, by the rules above."""
    if len(expected) != len(actual):
        return False
    if not expected:
        return True
    n_expected, n_actual = len(expected[0]), len(actual[0])
    for columns in permutations(range(n_actual), n_expected):
        picked = [tuple(row[i] for i in columns) for row in actual]
        if _rows_pair_up(expected, picked, tolerance):
            return True
    return False
