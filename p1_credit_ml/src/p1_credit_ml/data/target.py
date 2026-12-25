"""Label each loan as a default or not, and assign it to a split by approval fiscal year.

The rules are set by ADR 0001: a loan is a default if it was charged off within
`target.window_months` of its approval date. Loans with an incomplete window or no knowable
outcome are left out and counted. Loans in years outside the split are kept with a NULL split,
so the bad rate by vintage can show every year.

The three rules are SQL expressions over one loan row of the interim parquet file.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from p1_credit_ml.config import P1Config


def build_target(interim: Path, config: P1Config, out: Path) -> dict[str, int]:
    """Write the labelled loans to `out` and return the number of loans per exclusion reason.

    The returned dict has a "kept" entry for the loans written to `out`.
    """
    window = config.target.window_months
    as_of = config.raw_data.as_of
    split = config.split

    # Population: the reason a loan is left out, or NULL if it is kept. The first reason that
    # applies wins, so a cancelled loan from a year whose window is still open counts as
    # window_incomplete. Paid in full ('P I F' in the data) and EXEMPT loans are always kept.
    exclusion_reason = f"""CASE
        WHEN ApprovalDate + INTERVAL ({window}) MONTH > DATE '{as_of}' THEN 'window_incomplete'
        WHEN LoanStatus = 'CANCLD' THEN 'cancelled'
        WHEN LoanStatus = 'COMMIT' THEN 'undisbursed'
        WHEN LoanStatus = 'CHGOFF' AND ChargeOffDate IS NULL THEN 'chargeoff_undated'
    END"""

    # Default: charged off on or before the last day of the window, so a charge-off exactly
    # `window` months after approval counts.
    is_default = f"""CASE
        WHEN LoanStatus = 'CHGOFF' AND ChargeOffDate <= ApprovalDate + INTERVAL ({window}) MONTH
        THEN 1 ELSE 0
    END"""

    # Split by approval fiscal year; NULL for years outside all three.
    split_name = f"""CASE
        WHEN ApprovalFY BETWEEN {split.train.first} AND {split.train.last} THEN 'train'
        WHEN ApprovalFY BETWEEN {split.validation.first} AND {split.validation.last}
            THEN 'validation'
        WHEN ApprovalFY BETWEEN {split.test.first} AND {split.test.last} THEN 'test'
    END"""

    con = duckdb.connect()
    con.execute(
        f"CREATE TABLE loans AS "
        f"SELECT *, {exclusion_reason} AS exclusion_reason FROM '{interim.as_posix()}'"
    )
    counts = dict(
        con.execute(
            "SELECT coalesce(exclusion_reason, 'kept'), count(*) FROM loans GROUP BY 1"
        ).fetchall()
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT * EXCLUDE (exclusion_reason),
                   CAST({is_default} AS INTEGER) AS is_default,
                   CAST({split_name} AS VARCHAR) AS split
            FROM loans
            WHERE exclusion_reason IS NULL
        ) TO '{out.as_posix()}' (FORMAT parquet)
    """)
    return counts
