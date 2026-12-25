"""The target rules (ADR 0001) on a few hand-made loans, as of 2026-09-30 with a 36-month window.

| id | status | approved   | FY   | charged off | expected                                      |
|----|--------|------------|------|-------------|-----------------------------------------------|
| 1  | P I F  | 2015-03-02 | 2015 |             | kept, not a default, train                    |
| 2  | CHGOFF | 2015-03-02 | 2015 | 2018-03-02  | kept, default (exactly 36 months), train      |
| 3  | CHGOFF | 2015-03-02 | 2015 | 2018-03-03  | kept, not a default (a day late), train       |
| 4  | EXEMPT | 2022-05-01 | 2022 |             | kept, not a default, validation               |
| 5  | CANCLD | 2016-01-04 | 2016 |             | cancelled                                     |
| 6  | COMMIT | 2023-01-10 | 2023 |             | undisbursed                                   |
| 7  | CHGOFF | 2014-06-01 | 2014 | (none)      | chargeoff_undated                             |
| 8  | P I F  | 2023-09-30 | 2023 |             | kept: window ends on the as-of date, test     |
| 9  | P I F  | 2023-10-01 | 2024 |             | window_incomplete                             |
| 10 | CHGOFF | 2019-02-01 | 2019 | 2020-06-01  | kept, default, no split (year not used)       |
| 11 | CANCLD | 2024-02-01 | 2024 |             | window_incomplete (checked before cancelled)  |
"""

from pathlib import Path

import duckdb
import pytest

from p1_credit_ml.config import P1Config
from p1_credit_ml.data.target import build_target
from shared.config import load_typed_config

CONFIG = load_typed_config(P1Config, Path(__file__).parents[2] / "configs" / "base.yaml")

LOANS = """
    SELECT * FROM (VALUES
        (1,  'P I F',  DATE '2015-03-02', 2015, NULL),
        (2,  'CHGOFF', DATE '2015-03-02', 2015, DATE '2018-03-02'),
        (3,  'CHGOFF', DATE '2015-03-02', 2015, DATE '2018-03-03'),
        (4,  'EXEMPT', DATE '2022-05-01', 2022, NULL),
        (5,  'CANCLD', DATE '2016-01-04', 2016, NULL),
        (6,  'COMMIT', DATE '2023-01-10', 2023, NULL),
        (7,  'CHGOFF', DATE '2014-06-01', 2014, NULL),
        (8,  'P I F',  DATE '2023-09-30', 2023, NULL),
        (9,  'P I F',  DATE '2023-10-01', 2024, NULL),
        (10, 'CHGOFF', DATE '2019-02-01', 2019, DATE '2020-06-01'),
        (11, 'CANCLD', DATE '2024-02-01', 2024, NULL)
    ) AS t(id, LoanStatus, ApprovalDate, ApprovalFY, ChargeOffDate)
"""


@pytest.fixture
def labelled(tmp_path: Path) -> tuple[dict[str, int], dict[int, tuple[int, str | None]]]:
    interim = tmp_path / "interim.parquet"
    out = tmp_path / "target.parquet"
    con = duckdb.connect()
    con.execute(f"COPY ({LOANS}) TO '{interim.as_posix()}' (FORMAT parquet)")
    counts = build_target(interim, CONFIG, out)
    rows = con.execute(f"SELECT id, is_default, split FROM '{out.as_posix()}'").fetchall()
    return counts, {id_: (is_default, split) for id_, is_default, split in rows}


def test_exclusions_are_counted_by_reason(labelled):
    counts, _ = labelled
    assert counts == {
        "kept": 6,
        "window_incomplete": 2,
        "cancelled": 1,
        "undisbursed": 1,
        "chargeoff_undated": 1,
    }


def test_only_kept_loans_are_written(labelled):
    _, loans = labelled
    assert sorted(loans) == [1, 2, 3, 4, 8, 10]


def test_default_is_a_charge_off_within_36_months(labelled):
    _, loans = labelled
    assert {id_: d for id_, (d, _) in loans.items()} == {1: 0, 2: 1, 3: 0, 4: 0, 8: 0, 10: 1}


def test_split_follows_the_approval_fiscal_year(labelled):
    _, loans = labelled
    assert {id_: s for id_, (_, s) in loans.items()} == {
        1: "train",
        2: "train",
        3: "train",
        4: "validation",
        8: "test",
        10: None,
    }
