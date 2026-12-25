"""Load and profile run on a 3-row sample in the real SBA format (tests/data/raw_sample.csv).

The sample has one loan paid in full and two charged off: one exactly 36 months after approval
(inside the target window) and one a day later (outside it).
"""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from p1_credit_ml.config import P1Config
from p1_credit_ml.data.load import load
from p1_credit_ml.data.profile import profile
from shared.config import load_typed_config

HERE = Path(__file__).parents[1]
SAMPLE = HERE / "data" / "raw_sample.csv"
CONFIG = load_typed_config(P1Config, HERE.parent / "configs" / "base.yaml")
AS_OF = date(2026, 9, 30)


def test_load_types_columns_and_counts_rows(tmp_path: Path):
    out = tmp_path / "loans.parquet"
    manifest = load([SAMPLE], AS_OF, out)

    assert manifest["total_rows"] == 3
    assert manifest["files"][0] == {
        "name": "raw_sample.csv",
        "size_bytes": SAMPLE.stat().st_size,
        "rows": 3,
    }
    result = duckdb.connect().execute(
        f"SELECT * FROM '{out.as_posix()}' ORDER BY GrossApproval DESC"
    )
    columns = [d[0] for d in result.description]
    loan = dict(zip(columns, result.fetchone(), strict=True))  # the 150,000 loan
    assert loan["Program"] == "7A"  # the file pads it with a space
    assert loan["LocationID"] == "0012096"  # leading zeros kept
    assert loan["ApprovalDate"] == date(2015, 3, 2)
    assert loan["TermInMonths"] == 120
    assert loan["RevolverStatus"] is False
    assert loan["SoldSecMrktInd"] is None
    assert loan["source_file"] == "raw_sample.csv"


def test_load_rejects_different_columns(tmp_path: Path):
    changed = tmp_path / "changed.csv"
    changed.write_bytes(SAMPLE.read_bytes().replace(b'"BusinessAge"', b'"BusinessYears"', 1))
    with pytest.raises(ValueError, match="columns differ"):
        load([changed], AS_OF, tmp_path / "loans.parquet")


def test_load_rejects_rows_from_another_snapshot(tmp_path: Path):
    with pytest.raises(ValueError, match="3 rows have an AsOfDate other than 2026-06-30"):
        load([SAMPLE], date(2026, 6, 30), tmp_path / "loans.parquet")


def test_profile_uses_the_target_window_rule_for_charge_off_timing(tmp_path: Path):
    out = tmp_path / "loans.parquet"
    text = profile(out, load([SAMPLE], AS_OF, out), CONFIG)

    assert "| 2015 | 3 | 1 | 2 | 0 | 0 | 0 |" in text  # FY2015: 1 paid in full, 2 charged off
    assert "| 24 to 36 | 1 | 50.00% | 50.00% |" in text  # exactly 36 months: inside
    assert "| 36 to 48 | 1 | 50.00% | 100.00% |" in text  # one day later: outside
