"""Every metric end to end, on a small seeded bank built for the test.

Each card needs a file with the same name in golden/. To test one metric, run
`pytest p3_context_eval -k payment_count`.
"""

import math
from pathlib import Path

import pytest

from p3_context_eval.config import P3Config
from p3_context_eval.semantic.database import connect
from p3_context_eval.semantic.model import build_model, load_cards, load_tables, to_yaml
from p3_context_eval.semantic.schemas import aggregate
from p3_context_eval.semantic.views import column_name, load_view_target, view_sql
from shared.config import load_typed_config, read_yaml
from shared.generator import GeneratorConfig, build_world, write_world

ROOT = Path(__file__).parents[3]
PROJECT = ROOT / "p3_context_eval"
PATHS = load_typed_config(P3Config, PROJECT / "configs" / "base.yaml").semantic_layer
GOLDEN = {
    path.stem: {q["id"]: q["sql"] for q in read_yaml(path)["questions"]}
    for path in sorted((PROJECT / "golden").glob("*.yaml"))
}

# The golden questions, asked of the compiled view. {value} is the metric, such as SUM(fees_usd).
VIEW_QUERIES = {
    "{name}_total_last_quarter": """
        SELECT ROUND({value}, 2) FROM payments_view WHERE booking_quarter = '2026-Q2'
    """,
    "{name}_by_sector_last_quarter": """
        SELECT sector, ROUND({value}, 2) FROM payments_view
        WHERE booking_quarter = '2026-Q2' AND {column} IS NOT NULL GROUP BY sector
    """,
    "top_10_clients_by_{name}_last_quarter": """
        SELECT client_name, ROUND({value}, 2) AS total FROM payments_view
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


@pytest.fixture(scope="module")
def cards():
    return {card.name: card for card in load_cards(ROOT / PATHS.cards_dir)}


@pytest.fixture(scope="module")
def model(cards, tables):
    return build_model(list(cards.values()), tables)


@pytest.fixture(scope="module")
def target():
    return load_view_target(ROOT / PATHS.view_target)


@pytest.fixture(scope="module")
def connection(bank_db, model, target):
    return connect(bank_db, view_sql(model, target))


@pytest.fixture(scope="module", params=GOLDEN)
def card(request, cards):
    return cards[request.param]


@pytest.fixture(scope="module")
def rates(bank_db, tables):
    source = next(t.source for t in tables.tables if t.name == "usd_rates")
    return connect(bank_db, f"CREATE VIEW usd_rates AS {source}")


def same(left, right):
    if isinstance(left, str):
        return left == right
    return math.isclose(left, right, abs_tol=0.011)  # both sides are rounded to cents


def test_every_card_has_golden_queries(cards):
    assert set(cards) == set(GOLDEN)


@pytest.mark.parametrize("metric", GOLDEN)
def test_golden_queries_run_on_the_original_tables(bank_db, metric):
    # Only the template questions: the small bank covers January to June 2026, so questions
    # about 2025 return nothing here. test_question_set.py runs the rest on the full bank.
    templates = {question.format(name=metric) for question in VIEW_QUERIES}
    assert templates <= set(GOLDEN[metric])
    for question_id in templates:
        rows = connect(bank_db).execute(GOLDEN[metric][question_id]).fetchall()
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
    column = column_name(card.name, card.unit)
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


def test_view_verified_query_matches_golden_total(connection, target, card):
    """The card's verified query is the golden total itself. The view's must give the same."""
    verified = connection.execute(target.verified_queries[card.name]).fetchall()
    golden = connection.execute(GOLDEN[card.name][f"{card.name}_total_last_quarter"]).fetchall()

    assert len(verified) == 1
    assert same(verified[0][0], golden[0][0])


def test_payment_that_was_never_booked_has_no_value(connection, card):
    """Otherwise a question without a period would include rejected and pending payments."""
    (unbooked,) = connection.execute(
        f"SELECT count({column_name(card.name, card.unit)}) FROM payments_view "
        "WHERE booking_date IS NULL"
    ).fetchone()

    assert unbooked == 0


def test_every_payment_is_in_the_view_once_with_its_client(connection):
    (payments,) = connection.execute("SELECT count(*) FROM bank.main.payments").fetchone()

    assert connection.execute(
        "SELECT count(*), count(DISTINCT payment_id), count(client_id) FROM payments_view"
    ).fetchone() == (payments, payments, payments)


def test_fx_margin_matches_the_ledger(connection):
    """The bank's FX position accounts record the same margin, without using our formula.

    Reversals are left out, because the card counts payments that were later returned.
    """
    (ledger,) = connection.execute("""
        SELECT SUM(
            CASE WHEN l.entry_type = 'CRDT' THEN l.amount ELSE -l.amount END
            * CASE WHEN l.currency = 'USD' THEN 1
                   WHEN r.ccy_pair = l.currency || 'USD' THEN r.rate
                   ELSE 1 / r.rate END)
        FROM bank.main.ledger_entries l
        LEFT JOIN bank.main.fx_rates r
          ON r.date = l.booking_date
         AND r.ccy_pair IN (l.currency || 'USD', 'USD' || l.currency)
        WHERE l.account_id LIKE 'FXPOS-%' AND NOT l.is_reversal
    """).fetchone()
    (view,) = connection.execute("SELECT SUM(fx_margin_usd) FROM payments_view").fetchone()

    assert view > 0
    assert same(view, ledger)


def test_revenue_is_fees_plus_fx_margin(connection):
    revenue, parts = connection.execute(
        "SELECT SUM(revenue_usd), SUM(fees_usd) + SUM(fx_margin_usd) FROM payments_view"
    ).fetchone()

    assert same(revenue, parts)


def test_generated_files_are_up_to_date(model, target):
    """Fails after a card or table changes until `uv run task p3-build` is run."""
    generated = ROOT / PATHS.generated_dir

    assert (generated / "semantic_model.yaml").read_text(encoding="utf-8") == to_yaml(model)
    assert (generated / "view.sql").read_text(encoding="utf-8") == view_sql(
        model, target
    ).strip() + "\n"
