"""Load the SBA 7(a) FOIA CSVs into one typed parquet file.

Keeps every row and column. Only fixes types: dates and numbers get real types, Program loses its
padding space, whole-number columns become integers and Y/N flags become booleans. Which loans and
columns the model uses is decided later, in the target and feature steps.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import duckdb

# Every column in the SBA file, in file order, with the type DuckDB reads it as.
# Codes (zips, NAICS, lender IDs) stay text so leading zeros survive.
COLUMNS = {
    "AsOfDate": "DATE",
    "Program": "VARCHAR",
    "LocationID": "VARCHAR",
    "BorrName": "VARCHAR",
    "BorrStreet": "VARCHAR",
    "BorrCity": "VARCHAR",
    "BorrState": "VARCHAR",
    "BorrZip": "VARCHAR",
    "BankName": "VARCHAR",
    "BankFDICNumber": "VARCHAR",
    "BankNCUANumber": "VARCHAR",
    "BankStreet": "VARCHAR",
    "BankCity": "VARCHAR",
    "BankState": "VARCHAR",
    "BankZip": "VARCHAR",
    "GrossApproval": "DOUBLE",
    "SBAGuaranteedApproval": "DOUBLE",
    "ApprovalDate": "DATE",
    "ApprovalFY": "INTEGER",
    "FirstDisbursementDate": "DATE",
    "ProcessingMethod": "VARCHAR",
    "InitialInterestRate": "DOUBLE",
    "FixedorVariableInterestInd": "VARCHAR",
    "TermInMonths": "DOUBLE",  # written as "120.0"; made an integer below
    "NaicsCode": "VARCHAR",
    "NaicsDescription": "VARCHAR",
    "FranchiseCode": "VARCHAR",
    "FranchiseName": "VARCHAR",
    "ProjectCounty": "VARCHAR",
    "ProjectState": "VARCHAR",
    "SBADistrictOffice": "VARCHAR",
    "CongressionalDistrict": "VARCHAR",
    "BusinessType": "VARCHAR",
    "BusinessAge": "VARCHAR",
    "LoanStatus": "VARCHAR",
    "PaidInFullDate": "DATE",
    "ChargeOffDate": "DATE",
    "GrossChargeOffAmount": "DOUBLE",
    "RevolverStatus": "VARCHAR",  # Y/N; made a boolean below
    "JobsSupported": "DOUBLE",  # written as "6.0"; made an integer below
    "CollateralInd": "VARCHAR",  # Y/N
    "SoldSecMrktInd": "VARCHAR",  # Y/N
}


def load(raw_files: list[Path], as_of: date, out: Path) -> dict:
    """Write raw_files to one parquet file at out. Returns the manifest: what was read."""
    for path in raw_files:
        with path.open(newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        if header != list(COLUMNS):
            raise ValueError(f"{path.name}: columns differ from the expected 42 SBA columns")

    files = ", ".join(f"'{path.as_posix()}'" for path in raw_files)
    con = duckdb.connect()
    con.execute(f"""
        CREATE VIEW raw AS
        SELECT * FROM read_csv([{files}], header = true, columns = {COLUMNS}, filename = true)
    """)

    other_snapshot = con.execute(
        f"SELECT count(*) FROM raw WHERE AsOfDate IS DISTINCT FROM DATE '{as_of}'"
    ).fetchone()[0]
    if other_snapshot:
        raise ValueError(f"{other_snapshot:,} rows have an AsOfDate other than {as_of}")

    out.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT * EXCLUDE (filename) REPLACE (
                trim(Program) AS Program,
                CAST(TermInMonths AS INTEGER) AS TermInMonths,
                CAST(JobsSupported AS INTEGER) AS JobsSupported,
                RevolverStatus = 'Y' AS RevolverStatus,
                CollateralInd = 'Y' AS CollateralInd,
                SoldSecMrktInd = 'Y' AS SoldSecMrktInd
            ),
            parse_filename(filename) AS source_file
            FROM raw
        ) TO '{out.as_posix()}' (FORMAT parquet)
    """)

    rows = dict(
        con.execute(f"SELECT source_file, count(*) FROM '{out.as_posix()}' GROUP BY 1").fetchall()
    )
    return {
        "as_of": str(as_of),
        "files": [
            {"name": p.name, "size_bytes": p.stat().st_size, "rows": rows.get(p.name, 0)}
            for p in raw_files
        ],
        "total_rows": sum(rows.values()),
    }
