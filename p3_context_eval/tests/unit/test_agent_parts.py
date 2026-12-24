"""The parts that ask() connects: context, SQL check, running the query and showing the result."""

from datetime import date

import pytest

from p3_context_eval.agent.answer import run_query, to_text
from p3_context_eval.agent.context import AgentContext, Version, allowed_tables, semantic_context
from p3_context_eval.agent.schemas import (
    ClarifyingQuestion,
    CouldNotAnswer,
    CouldNotAnswerError,
    Query,
    Refusal,
    Result,
)
from p3_context_eval.agent.sql_check import check_query


def query(sql, *metrics):
    return Query(metrics=metrics or ["fees"], title="Fees, Q2 2026", sql=sql)


@pytest.fixture(scope="module")
def v3(view_target):
    """What the SQL check needs from v3's context: its version and the view it may read."""
    tables = allowed_tables(Version.V3, view_target)
    return AgentContext(version=Version.V3, text="", allowed_tables=tables)


# --- context -------------------------------------------------------------------


def test_context_has_every_metric_and_view_column(semantic_model, view_target):
    text = semantic_context(semantic_model, view_target)

    for metric in semantic_model.model.metrics:
        assert f"### {metric.name}\n" in text
        assert metric.description in text
        assert view_target.verified_queries[metric.name] in text
    for dataset in semantic_model.model.datasets:
        for field in dataset.fields:
            if field.dimension:
                assert f"- {field.name}: {field.description}" in text


def test_context_leaves_out_the_original_tables(semantic_model, view_target):
    text = semantic_context(semantic_model, view_target)

    assert "bank.main" not in text
    assert "usd_per_unit" not in text
    assert "COUNT(DISTINCT payment_count)" in text


# --- SQL check -----------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT SUM(fees_usd) FROM payments_view;",
        "select sum(p.FEES_USD) from PAYMENTS_VIEW p",
        "WITH q AS (SELECT sector, SUM(fees_usd) AS f FROM payments_view GROUP BY 1) "
        "SELECT * FROM q WHERE f > 5",
        "SELECT (SELECT SUM(fees_usd) FROM payments_view WHERE booking_quarter = '2026-Q2') "
        "/ (SELECT SUM(fees_usd) FROM payments_view)",
    ],
)
def test_select_on_the_view_passes(semantic_model, v3, sql):
    check_query(query(sql), semantic_model, v3)


def test_view_verified_queries_pass(semantic_model, view_target, v3):
    for name, sql in view_target.verified_queries.items():
        check_query(query(sql, name), semantic_model, v3)


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("DROP TABLE payments_view", "not a valid SELECT"),
        ("SELEC 1", "not a valid SELECT"),
        ("-- nothing", "exactly one statement"),
        ("SELECT SUM(fees_usd) FROM payments_view; SELECT 1", "exactly one statement"),
        ("SELECT SUM(fee_amount) AS fees_usd FROM bank.main.fees", "not bank.main.fees"),
        (
            "SELECT SUM(fees_usd) FROM payments_view WHERE client_id IN "
            "(SELECT client_id FROM bank.main.clients)",
            "not bank.main.clients",
        ),
        ("SELECT fees_usd FROM payments_view JOIN read_csv('x.csv') USING (id)", "TABLE_FUNCTION"),
        ("SELECT fees_usd FROM payments_view, 'x.csv'", "not x.csv"),
        ("SELECT SUM(fees_usd) FROM (VALUES (5)) AS t(fees_usd)", "EXPRESSION_LIST"),
        ("SELECT 92377.03 AS fees_usd", "does not read payments_view"),
        (
            "WITH payments_view AS (SELECT 5 AS fees_usd) SELECT fees_usd FROM payments_view",
            "defines its own",
        ),
    ],
)
def test_other_sql_is_rejected(semantic_model, v3, sql, reason):
    with pytest.raises(CouldNotAnswerError, match=reason):
        check_query(query(sql), semantic_model, v3)


@pytest.mark.parametrize(
    ("column", "named", "reason"),
    [
        ("revenue_usd", "fees", "The SQL uses revenue, but the reply names fees"),
        ("sector", "fees", "uses no metric"),
        ("fees_usd", "profit", "no metric called profit"),
    ],
)
def test_definition_shown_must_match_the_sql(semantic_model, v3, column, named, reason):
    with pytest.raises(CouldNotAnswerError, match=reason):
        check_query(query(f"SELECT {column} FROM payments_view", named), semantic_model, v3)


# --- running and showing -------------------------------------------------------


def test_answer_has_figures_definition_and_data_date(semantic_model, small_view):
    sql = "SELECT SUM(fees_usd) AS fees_usd FROM payments_view WHERE booking_quarter = '2026-Q2'"
    answer = run_query(query(sql), semantic_model, small_view)

    assert answer.columns == ["fees_usd"]
    assert answer.rows == [(30.5,)]
    assert answer.data_to == date(2026, 6, 30)
    assert [(m.name, m.version, m.unit) for m in answer.metrics] == [("fees", 1, "USD")]


def test_filter_that_matches_nothing_gives_no_figure(semantic_model, small_view):
    sql = "SELECT SUM(fees_usd) FROM payments_view WHERE sector = 'Energy sector'"
    with pytest.raises(CouldNotAnswerError, match="No payments match"):
        run_query(query(sql), semantic_model, small_view)


def test_answer_text_shows_everything_the_user_needs(semantic_model, small_view):
    sql = "SELECT 2026 AS year, SUM(fees_usd) * 1000 AS f FROM payments_view"
    answer = run_query(query(sql), semantic_model, small_view)
    text = to_text(Result(question="?", outcome=answer))

    for part in ("Fees, Q2 2026", "2026  35,500.00", "fees v1", sql, "Data runs to 2026-06-30"):
        assert part in text


def test_long_results_are_cut_when_shown(semantic_model, small_view):
    sql = "SELECT a.fees_usd FROM payments_view a, payments_view b, payments_view c"
    text = to_text(Result(question="?", outcome=run_query(query(sql), semantic_model, small_view)))

    assert "... and 14 more rows" in text


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        (ClarifyingQuestion(question="Which period?"), "Please clarify: Which period?"),
        (Refusal(reason="No costs."), "This can't be answered from the data: No costs."),
        (CouldNotAnswer(reason="Bad SQL", sql="SELEC"), "Could not answer: Bad SQL"),
    ],
)
def test_other_outcomes_as_text(outcome, expected):
    assert to_text(Result(question="?", outcome=outcome)).startswith(expected)
