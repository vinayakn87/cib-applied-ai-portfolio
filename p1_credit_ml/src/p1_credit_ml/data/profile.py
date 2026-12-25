"""Describe the loaded SBA data as markdown: counts, nulls, codings and data checks.

Descriptive only: no target, no loans dropped. Default rates come in the target step.
No timestamp, so rerunning on the same files gives the same file.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from p1_credit_ml.config import P1Config


def md_table(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    result = con.execute(sql)
    columns = [d[0] for d in result.description]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in result.fetchall():
        cells = ["" if v is None else f"{v:,}" if isinstance(v, int) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def profile(interim: Path, manifest: dict, config: P1Config) -> str:
    con = duckdb.connect()
    con.execute(f"CREATE VIEW loans AS SELECT * FROM '{interim.as_posix()}'")
    first, last = config.split.train.first, config.split.test.last
    train = config.split.train
    as_of = config.raw_data.as_of
    window = config.target.window_months

    files = ["| File | Rows | MB |", "|---|---|---|"]
    for f in manifest["files"]:
        files.append(f"| {f['name']} | {f['rows']:,} | {f['size_bytes'] / 1e6:,.1f} |")
    files.append(f"| Total | {manifest['total_rows']:,} | |")

    sections = [
        ("Source files", f"SBA FOIA 7(a) files, all as of {manifest['as_of']}.", "\n".join(files)),
        (
            "Loans by approval fiscal year and status",
            "Every loan in the files. The last fiscal year ends at the snapshot date.",
            md_table(
                con,
                """
                SELECT ApprovalFY::VARCHAR AS "Approval FY", count(*) AS Loans,
                    count(*) FILTER (LoanStatus = 'P I F') AS "P I F",
                    count(*) FILTER (LoanStatus = 'CHGOFF') AS CHGOFF,
                    count(*) FILTER (LoanStatus = 'EXEMPT') AS EXEMPT,
                    count(*) FILTER (LoanStatus = 'CANCLD') AS CANCLD,
                    count(*) FILTER (LoanStatus = 'COMMIT') AS "COMMIT"
                FROM loans GROUP BY 1 ORDER BY 1""",
            ),
        ),
        (
            "Loan status",
            "Status at the snapshot date, as coded in the file (see the data dictionary).",
            md_table(
                con,
                """
                SELECT LoanStatus AS Status, count(*) AS Loans,
                    printf('%.2f%%', 100 * count(*) / sum(count(*)) OVER ()) AS Share
                FROM loans GROUP BY 1 ORDER BY 2 DESC""",
            ),
        ),
        (
            "Nulls by column",
            "Over all loans. Empty fields in the file are loaded as null.",
            md_table(
                con,
                """
                WITH filled AS (
                    UNPIVOT (SELECT count(COLUMNS(*)) FROM loans)
                    ON COLUMNS(*) INTO NAME "Column" VALUE filled)
                SELECT "Column", n - filled AS Nulls,
                    printf('%.2f%%', 100 * (n - filled) / n) AS "Null rate"
                FROM filled, (SELECT count(*) AS n FROM loans)""",
            ),
        ),
        (
            f"Business age codes by approval fiscal year, FY{first}-FY{last}",
            "The coding changes part-way through FY2018 (problem statement, section 5).",
            md_table(
                con,
                f"""
                PIVOT (SELECT coalesce(BusinessAge, '(empty)') AS "Business age", ApprovalFY
                       FROM loans WHERE ApprovalFY BETWEEN {first} AND {last})
                ON ApprovalFY USING count(*) ORDER BY "Business age" """,
            ),
        ),
        (
            f"Loan mix by approval fiscal year, FY{first}-FY{last}",
            "Floating rate is the share of loans with a rate type given. Cancelled loans are "
            "included.",
            md_table(
                con,
                f"""
                SELECT ApprovalFY::VARCHAR AS "Approval FY", count(*) AS Loans,
                    median(GrossApproval)::BIGINT AS "Median amount",
                    printf('%.1f%%', 100 * avg(SBAGuaranteedApproval / GrossApproval))
                        AS "Mean guaranteed share",
                    printf('%.1f%%', 100 * avg((FixedorVariableInterestInd = 'V')::INT))
                        AS "Floating rate"
                FROM loans WHERE ApprovalFY BETWEEN {first} AND {last}
                GROUP BY 1 ORDER BY 1""",
            ),
        ),
        (
            f"Months from approval to charge-off, loans approved FY{train.first}-FY{train.last}",
            "Every charge-off with a date, up to the snapshot. A band from a to b counts "
            "charge-offs more than a and at most b months after approval, the same rule as the "
            "target window.",
            md_table(
                con,
                f"""
                SELECT band AS "Months after approval", count(*) AS "Charge-offs",
                    printf('%.2f%%', 100 * count(*) / sum(count(*)) OVER ()) AS Share,
                    printf('%.2f%%', 100 * sum(count(*)) OVER (ORDER BY band)
                        / sum(count(*)) OVER ()) AS "Cumulative share"
                FROM (
                    SELECT CASE
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL 12 MONTH THEN '0 to 12'
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL 24 MONTH THEN '12 to 24'
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL 36 MONTH THEN '24 to 36'
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL 48 MONTH THEN '36 to 48'
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL 60 MONTH THEN '48 to 60'
                        ELSE 'more than 60' END AS band
                    FROM loans
                    WHERE LoanStatus = 'CHGOFF' AND ChargeOffDate IS NOT NULL
                        AND ApprovalFY BETWEEN {train.first} AND {train.last})
                GROUP BY band ORDER BY band""",
            ),
        ),
        (
            f"Loan term by loan status, loans approved {train}",
            "Lenders set terms in whole years. A charged-off loan whose term is not a whole "
            "number of years suggests the field was rewritten after the loan went bad.",
            md_table(
                con,
                f"""
                SELECT CASE
                        WHEN LoanStatus != 'CHGOFF' THEN LoanStatus
                        WHEN ChargeOffDate <= ApprovalDate + INTERVAL {window} MONTH
                            THEN 'CHGOFF within {window} months'
                        ELSE 'CHGOFF later or undated' END AS "Loan status",
                    count(*) AS Loans,
                    printf('%.1f%%', 100 * avg((TermInMonths % 12 = 0)::INTEGER))
                        AS "Term in whole years",
                    median(TermInMonths)::INTEGER AS "Median term (months)"
                FROM loans
                WHERE ApprovalFY BETWEEN {train.first} AND {train.last}
                    AND LoanStatus IN ('P I F', 'EXEMPT', 'CHGOFF')
                GROUP BY 1 ORDER BY 1""",
            ),
        ),
        (
            f"Loan term by approval fiscal year, FY{first}-FY{last}, loans not charged off",
            "Loans paid in full or exempt only, because charged-off loans have rewritten terms.",
            md_table(
                con,
                f"""
                SELECT ApprovalFY::VARCHAR AS "Approval FY", count(*) AS Loans,
                    median(TermInMonths)::INTEGER AS "Median term (months)",
                    printf('%.1f%%', 100 * avg((TermInMonths >= 120)::INTEGER))
                        AS "120 months or more"
                FROM loans
                WHERE ApprovalFY BETWEEN {first} AND {last}
                    AND LoanStatus IN ('P I F', 'EXEMPT')
                GROUP BY 1 ORDER BY 1""",
            ),
        ),
        (
            "Data checks",
            "Rows that look wrong. They stay in the interim file; the target and feature steps "
            "decide what to do with them.",
            md_table(
                con,
                f"""
                UNPIVOT (
                    SELECT
                        count(*) FILTER (LoanStatus = 'CHGOFF' AND ChargeOffDate IS NULL)
                            AS "Charged off, with no charge-off date",
                        count(*) FILTER (ChargeOffDate > DATE '{as_of}')
                            AS "Charge-off date after the snapshot date",
                        count(*) FILTER (ChargeOffDate < ApprovalDate)
                            AS "Charge-off date before the approval date",
                        count(*) FILTER (FirstDisbursementDate > DATE '{as_of}')
                            AS "First disbursement after the snapshot date",
                        count(*) FILTER (SBAGuaranteedApproval > GrossApproval)
                            AS "Guaranteed amount above the loan amount",
                        count(*) FILTER (TermInMonths = 0) AS "Term of 0 months"
                    FROM loans)
                ON COLUMNS(*) INTO NAME "Check" VALUE Loans""",
            ),
        ),
        (
            "Charge-offs by month of charge-off, last months of the snapshot",
            "A month far below its neighbours, or charge-offs after the snapshot date, would "
            "affect the target for recent approvals.",
            md_table(
                con,
                f"""
                SELECT strftime(ChargeOffDate, '%Y-%m') AS "Charge-off month",
                    count(*) AS "Charge-offs"
                FROM loans
                WHERE ChargeOffDate >= date_trunc('month', DATE '{as_of}') - INTERVAL 13 MONTH
                GROUP BY 1 ORDER BY 1""",
            ),
        ),
    ]

    text = "# Data profile: SBA 7(a) loans\n\n"
    text += f"Written by `uv run task p1-profile` from the files as of {as_of}. "
    text += "Do not edit by hand.\n"
    for title, note, table in sections:
        text += f"\n## {title}\n\n{note}\n\n{table}\n"
    return text
