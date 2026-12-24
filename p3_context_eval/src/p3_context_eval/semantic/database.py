"""Opens the bank read-only and runs any statements on top of it, such as creating the view."""

from __future__ import annotations

from pathlib import Path

import duckdb


def connect(bank_db: Path, *statements: str) -> duckdb.DuckDBPyConnection:
    """In-memory connection with the bank attached as ``bank`` and the statements run.

    The view lives in memory, so the bank file is never changed and can be rebuilt freely.
    """
    if not bank_db.exists():
        raise FileNotFoundError(f"{bank_db} does not exist. Run `uv run task data` first.")
    connection = duckdb.connect()
    path = str(bank_db).replace("'", "''")
    connection.execute(f"ATTACH '{path}' AS bank (READ_ONLY)")
    for statement in statements:
        connection.execute(statement)
    return connection
