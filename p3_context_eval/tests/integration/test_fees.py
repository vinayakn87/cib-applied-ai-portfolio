"""The fees metric end to end, on a small seeded bank built for the test."""

import math
from pathlib import Path

import pytest

from p3_context_eval.config import P3Config
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import build_model, load_cards, load_tables, to_yaml
from p3_context_eval.semantic.views import view_sql
from shared.config import load_typed_config, read_yaml
from shared.generator import GeneratorConfig, build_world, write_world

ROOT = Path(__file__).parents[3]
PROJECT = ROOT / "p3_context_eval"
PATHS = load_typed_config(P3Config, PROJECT / "configs" / "base.yaml").semantic_layer
GOLDEN = {q["id"]: q for q in read_yaml(PROJECT / "golden" / "fees.yaml")["questions"]}

# The same questions, asked of the semantic view.
VIEW_QUERIES = {
    "fees_total_last_quarter": """
        SELECT ROUND(SUM(fees_usd), 2) FROM payments_view WHERE booking_quarter = '2026-Q2'
    """,
    "fees_by_sector_last_quarter": """
        SELECT sector, ROUND(SUM(fees_usd), 2) FROM payments_view
        WHERE booking_quarter = '2026-Q2' AND fees_usd IS NOT NULL GROUP BY sector
    """,
    "top_10_clients_by_fees_last_quarter": """
        SELECT client_id, client_name, ROUND(SUM(fees_usd), 2) AS fees FROM payments_view
        WHERE booking_quarter = '2026-Q2' AND fees_usd IS NOT NULL
        GROUP BY client_id, client_name
        ORDER BY fees DESC, client_id LIMIT 10
    """,
}


@pytest.fixture(scope="module")
def bank_db(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bank")
    small = folder / "small.yaml"
    small.write_text(
        "start_date: 2026-01-01\nmonths: 6\nn_clients: 60\nn_accounts: 220\n"
        "n_payments: 4000\nmin_account_history_days: 30\n"
    )
    config = load_typed_config(GeneratorConfig, ROOT / "shared/configs/generator.yaml", small)
    write_world(build_world(config), folder / "bank.duckdb")
    return folder / "bank.duckdb"


@pytest.fixture(scope="module")
def tables():
    return load_tables(ROOT / PATHS.tables_file)


@pytest.fixture(scope="module")
def model(tables):
    return build_model(load_cards(ROOT / PATHS.cards_dir), tables)


@pytest.fixture(scope="module")
def connection(bank_db, model):
    return connect(bank_db, view_sql(model))


def same(left, right):
    if isinstance(left, str):
        return left == right
    return math.isclose(left, right, abs_tol=0.011)  # both sides are rounded to cents


@pytest.mark.parametrize("question", GOLDEN)
def test_golden_queries_run_on_the_original_tables(bank_db, question):
    rows = connect(bank_db).execute(GOLDEN[question]["sql"]).fetchall()

    assert rows
    assert all(value is not None for row in rows for value in row)


def test_usd_rates_cover_every_fee_exactly_once(bank_db, tables):
    """TODO 2."""
    rates = next(t.source for t in tables.tables if t.name == "usd_rates")
    connection = connect(bank_db, f"CREATE VIEW usd_rates AS {rates}")

    duplicates = connection.execute(
        "SELECT date, currency FROM usd_rates GROUP BY ALL HAVING count(*) > 1"
    ).fetchall()
    missing = connection.execute("""
        SELECT f.fee_currency, count(*)
        FROM bank.main.fees f
        JOIN bank.main.payments p USING (payment_id)
        LEFT JOIN usd_rates r ON r.date = p.booking_date AND r.currency = f.fee_currency
        WHERE r.usd_per_unit IS NULL
        GROUP BY ALL
    """).fetchall()

    assert duplicates == []
    assert missing == []


def test_usd_rates_point_the_right_way(bank_db, tables):
    """TODO 2. One yen is worth less than one dollar, one pound is worth more."""
    rates = next(t.source for t in tables.tables if t.name == "usd_rates")
    connection = connect(bank_db, f"CREATE VIEW usd_rates AS {rates}")

    average = dict(
        connection.execute(
            "SELECT currency, avg(usd_per_unit) FROM usd_rates GROUP BY 1"
        ).fetchall()
    )

    assert average["USD"] == 1
    assert average["JPY"] < 0.1
    assert average["GBP"] > 1


@pytest.mark.parametrize("question", GOLDEN)
def test_view_matches_golden_query(connection, question):
    """TODO 1, 2 and 3 together."""
    golden = sorted(connection.execute(GOLDEN[question]["sql"]).fetchall())
    from_view = sorted(connection.execute(VIEW_QUERIES[question]).fetchall())

    assert len(from_view) == len(golden)
    for view_row, golden_row in zip(from_view, golden, strict=True):
        assert all(same(v, g) for v, g in zip(view_row, golden_row, strict=True)), (
            f"view {view_row}, golden {golden_row}"
        )


def test_verified_query_matches_golden_total(connection, model):
    """TODO 1, 2 and 3 together. This is what makes the card's query "verified"."""
    (metric,) = model.model.metrics
    verified = connection.execute(metric.ai_context.verified_query).fetchall()
    golden = connection.execute(GOLDEN["fees_total_last_quarter"]["sql"]).fetchall()

    assert len(verified) == 1
    assert same(verified[0][0], golden[0][0])


def test_every_payment_is_in_the_view_once_with_its_client(connection):
    (payments,) = connection.execute("SELECT count(*) FROM bank.main.payments").fetchone()

    assert connection.execute(
        "SELECT count(*), count(DISTINCT payment_id), count(client_id) FROM payments_view"
    ).fetchone() == (payments, payments, payments)


def test_generated_files_are_up_to_date(model):
    """Fails after a card or table changes until `uv run task p3-build` is run."""
    generated = ROOT / PATHS.generated_dir

    assert (generated / "semantic_model.yaml").read_text(encoding="utf-8") == to_yaml(model)
    assert (generated / "view.sql").read_text(encoding="utf-8") == view_sql(model).strip() + "\n"
