"""TODO 3: view_sql, tested on a tiny hand-made database. Independent of TODO 1 and 2."""

import duckdb
import pytest

from p3_context_eval.semantic.model import build_model
from p3_context_eval.semantic.schemas import KnowledgeCard, TablesFile
from p3_context_eval.semantic.views import view_sql


def table(name, source, key, columns):
    return {"name": name, "source": source, "key": key, "description": name, "columns": columns}


@pytest.fixture
def connection():
    tables = TablesFile(
        name="test_bank",
        description="Test",
        view="test_view",
        base="payments",
        tables=[
            table(
                "payments",
                "main.raw_payments",
                ["id"],
                [
                    {"name": "id", "in_view": True},
                    {"name": "month", "sql": "SUBSTRING(day, 1, 7)", "in_view": True},
                    {"name": "day"},
                ],
            ),
            table(
                "fees",
                "main.raw_fees",
                ["id"],
                [{"name": "id"}, {"name": "amount"}, {"name": "currency"}, {"name": "day"}],
            ),
            table(
                "rates",
                "SELECT day, ccy AS currency, usd FROM main.raw_rates",
                ["day", "currency"],
                [{"name": "day"}, {"name": "currency"}, {"name": "usd"}],
            ),
        ],
        joins=[
            {"from": "payments", "to": "fees", "from_columns": ["id"], "to_columns": ["id"]},
            {
                "from": "fees",
                "to": "rates",
                "from_columns": ["day", "currency"],
                "to_columns": ["day", "currency"],
            },
        ],
    )
    card = KnowledgeCard(
        name="fees",
        domain="Test",
        version=1,
        status="draft",
        unit="USD",
        meaning={"definition": "Test"},
        usage={"example_questions": ["Test"]},
        computation={
            "value": "fees.amount * rates.usd",
            "aggregation": "SUM",
            "verified_query": "SELECT SUM(fees_usd) FROM test_view",
        },
        governance={"owner": "Test"},
    )
    connection = duckdb.connect()
    connection.execute("""
        CREATE TABLE raw_payments AS SELECT * FROM
            (VALUES (1, '2026-04-01'), (2, '2026-04-02'), (3, '2026-05-01')) t (id, day);
        CREATE TABLE raw_fees AS SELECT * FROM
            (VALUES (1, 10, 'EUR', '2026-04-01'), (2, 10, 'EUR', '2026-04-02'))
            t (id, amount, currency, day);
        CREATE TABLE raw_rates AS SELECT * FROM
            (VALUES ('2026-04-01', 'EUR', 2), ('2026-04-02', 'EUR', 3), ('2026-04-01', 'GBP', 9))
            t (day, ccy, usd);
    """)
    connection.execute(view_sql(build_model([card], tables)))
    return connection


def test_view_has_breakdowns_then_metrics(connection):
    columns = [row[0] for row in connection.execute("DESCRIBE test_view").fetchall()]

    assert columns == ["id", "month", "fees_usd"]  # `day` is not marked in_view


def test_each_fee_uses_the_rate_of_its_own_day_and_currency(connection):
    rows = connection.execute("SELECT id, fees_usd FROM test_view WHERE id < 3 ORDER BY id")

    assert rows.fetchall() == [(1, 20), (2, 30)]


def test_payment_without_a_fee_is_kept(connection):
    assert connection.execute("SELECT * FROM test_view WHERE id = 3").fetchall() == [
        (3, "2026-05", None)
    ]


def test_one_row_per_payment(connection):
    assert connection.execute("SELECT count(*) FROM test_view").fetchone() == (3,)
