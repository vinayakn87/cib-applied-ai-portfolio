"""Every metric end to end, on a small seeded bank built for the test.

A metric is tested when it has a file in golden/. Each one is tested with only its own card, so
an unfinished card does not affect the others: `pytest p3_context_eval -k payment_count`.
"""

import math
from pathlib import Path

import pytest

from p3_context_eval.config import P3Config
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import build_model, load_cards, load_tables, to_yaml
from p3_context_eval.semantic.schemas import KnowledgeCard, aggregate
from p3_context_eval.semantic.views import view_sql
from shared.config import load_typed_config, read_yaml
from shared.generator import GeneratorConfig, build_world, write_world

ROOT = Path(__file__).parents[3]
PROJECT = ROOT / "p3_context_eval"
PATHS = load_typed_config(P3Config, PROJECT / "configs" / "base.yaml").semantic_layer
GOLDEN = {
    path.stem: {q["id"]: q["sql"] for q in read_yaml(path)["questions"]}
    for path in sorted((PROJECT / "golden").glob("*.yaml"))
}

# The golden questions, asked of the semantic view. {value} is the metric, such as SUM(fees_usd).
VIEW_QUERIES = {
    "{name}_total_last_quarter": """
        SELECT ROUND({value}, 2) FROM payments_view WHERE booking_quarter = '2026-Q2'
    """,
    "{name}_by_sector_last_quarter": """
        SELECT sector, ROUND({value}, 2) FROM payments_view
        WHERE booking_quarter = '2026-Q2' AND {column} IS NOT NULL GROUP BY sector
    """,
    "top_10_clients_by_{name}_last_quarter": """
        SELECT client_id, client_name, ROUND({value}, 2) AS total FROM payments_view
        WHERE booking_quarter = '2026-Q2' AND {column} IS NOT NULL
        GROUP BY client_id, client_name
        ORDER BY total DESC, client_id LIMIT 10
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


@pytest.fixture(scope="module", params=GOLDEN)
def card(request):
    return load_typed_config(KnowledgeCard, ROOT / PATHS.cards_dir / f"{request.param}.yaml")


@pytest.fixture(scope="module")
def connection(bank_db, card, tables):
    return connect(bank_db, view_sql(build_model([card], tables)))


@pytest.fixture(scope="module")
def rates(bank_db, tables):
    source = next(t.source for t in tables.tables if t.name == "usd_rates")
    return connect(bank_db, f"CREATE VIEW usd_rates AS {source}")


def same(left, right):
    if isinstance(left, str):
        return left == right
    return math.isclose(left, right, abs_tol=0.011)  # both sides are rounded to cents


@pytest.mark.parametrize("metric", GOLDEN)
def test_golden_queries_run_on_the_original_tables(bank_db, metric):
    assert set(GOLDEN[metric]) == {question.format(name=metric) for question in VIEW_QUERIES}
    for sql in GOLDEN[metric].values():
        rows = connect(bank_db).execute(sql).fetchall()
        assert rows
        assert all(value is not None for row in rows for value in row)


def test_every_booked_payment_has_exactly_one_rate(rates):
    duplicates = rates.execute(
        "SELECT date, currency FROM usd_rates GROUP BY ALL HAVING count(*) > 1"
    ).fetchall()
    missing = rates.execute("""
        SELECT p.currency, count(*)
        FROM bank.main.payments p
        LEFT JOIN usd_rates r ON r.date = p.booking_date AND r.currency = p.currency
        WHERE p.booking_date IS NOT NULL AND r.usd_per_unit IS NULL
        GROUP BY ALL
    """).fetchall()

    assert duplicates == []
    assert missing == []


def test_usd_rates_point_the_right_way(rates):
    """One yen is worth less than one dollar, one pound is worth more."""
    average = dict(
        rates.execute("SELECT currency, avg(usd_per_unit) FROM usd_rates GROUP BY 1").fetchall()
    )

    assert average["USD"] == 1
    assert average["JPY"] < 0.1
    assert average["GBP"] > 1


def test_each_fee_is_in_the_currency_of_its_payment(bank_db):
    """tables.yaml joins one rate per payment and uses it for the fee as well."""
    different = connect(bank_db).execute("""
        SELECT payment_id FROM bank.main.fees JOIN bank.main.payments USING (payment_id)
        WHERE fee_currency <> currency
    """)

    assert different.fetchall() == []


@pytest.mark.parametrize("question", VIEW_QUERIES)
def test_view_matches_golden_query(connection, card, question):
    column = card.view_column
    value = aggregate(card.computation.aggregation, column)
    view_query = VIEW_QUERIES[question].format(value=value, column=column)
    golden_query = GOLDEN[card.name][question.format(name=card.name)]

    from_view = sorted(connection.execute(view_query).fetchall())
    golden = sorted(connection.execute(golden_query).fetchall())

    assert len(from_view) == len(golden)
    for view_row, golden_row in zip(from_view, golden, strict=True):
        assert all(same(v, g) for v, g in zip(view_row, golden_row, strict=True)), (
            f"view {view_row}, golden {golden_row}"
        )


def test_verified_query_matches_golden_total(connection, card):
    """This is what makes the card's query "verified"."""
    verified = connection.execute(card.computation.verified_query).fetchall()
    golden = connection.execute(GOLDEN[card.name][f"{card.name}_total_last_quarter"]).fetchall()

    assert len(verified) == 1
    assert same(verified[0][0], golden[0][0])


def test_payment_that_was_never_booked_has_no_value(connection, card):
    """Otherwise a question without a period would include rejected and pending payments."""
    (unbooked,) = connection.execute(
        f"SELECT count({card.view_column}) FROM payments_view WHERE booking_date IS NULL"
    ).fetchone()

    assert unbooked == 0


def test_every_payment_is_in_the_view_once_with_its_client(connection):
    (payments,) = connection.execute("SELECT count(*) FROM bank.main.payments").fetchone()

    assert connection.execute(
        "SELECT count(*), count(DISTINCT payment_id), count(client_id) FROM payments_view"
    ).fetchone() == (payments, payments, payments)


def test_generated_files_are_up_to_date(tables):
    """Fails after a card or table changes until `uv run task p3-build` is run."""
    model = build_model(load_cards(ROOT / PATHS.cards_dir), tables)
    generated = ROOT / PATHS.generated_dir

    assert (generated / "semantic_model.yaml").read_text(encoding="utf-8") == to_yaml(model)
    assert (generated / "view.sql").read_text(encoding="utf-8") == view_sql(model).strip() + "\n"
