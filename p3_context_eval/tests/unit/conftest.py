"""The real semantic model and view target, on a tiny hand-made view so that expected figures
are obvious. A tiny bank payments table gives the data date, as the real bank does."""

from pathlib import Path

import duckdb
import pytest

from p3_context_eval.semantic.model import load_model
from p3_context_eval.semantic.views import load_view_target

SEMANTIC_LAYER = Path(__file__).parents[2] / "semantic_layer"
GENERATED = SEMANTIC_LAYER / "generated"


@pytest.fixture(scope="session")
def semantic_model():
    return load_model(GENERATED / "semantic_model.yaml")


@pytest.fixture(scope="session")
def view_target():
    return load_view_target(SEMANTIC_LAYER / "targets" / "duckdb_view.yaml")


@pytest.fixture
def small_view():
    with duckdb.connect() as connection:
        connection.execute("""
            CREATE TABLE payments_view AS SELECT * FROM (VALUES
                ('P1', 'energy', DATE '2026-03-31', '2026-Q1', 5.0, 1.0, 6.0, 100.0, 'P1'),
                ('P2', 'energy', DATE '2026-04-10', '2026-Q2', 10.0, 2.0, 12.0, 200.0, 'P2'),
                ('P3', 'retail', DATE '2026-06-30', '2026-Q2', 20.5, 0.0, 20.5, 300.0, 'P3'),
                ('P4', 'retail', NULL, NULL, NULL, NULL, NULL, NULL, NULL)
            ) AS t(payment_id, sector, booking_date, booking_quarter, fees_usd, fx_margin_usd,
                   revenue_usd, payment_value_usd, payment_count)
        """)
        connection.execute("ATTACH ':memory:' AS bank")
        connection.execute("""
            CREATE TABLE bank.main.payments AS
            SELECT payment_id, booking_date, 'USD' AS currency FROM payments_view
        """)
        yield connection
