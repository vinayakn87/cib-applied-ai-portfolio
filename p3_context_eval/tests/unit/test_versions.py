"""The three versions: what each context holds, which tables its SQL may read, and ask() with v1."""

from datetime import date
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from p3_context_eval.agent.agent import ask
from p3_context_eval.agent.context import (
    BANK_TABLES,
    DICTIONARY_INTRO,
    AgentContext,
    Version,
    allowed_tables,
    build_context,
    semantic_context,
    table_context,
)
from p3_context_eval.agent.schemas import Answer, CouldNotAnswerError, Query
from p3_context_eval.agent.sql_check import check_query
from p3_context_eval.evaluation.golden import VERIFIED_GOLDEN_ID, load_golden

GOLDEN = Path(__file__).parents[2] / "golden"
BANK_SQL = "SELECT SUM(f.fee_amount) AS fees FROM bank.main.fees f"
VIEW_SQL = "SELECT SUM(fees_usd) AS fees_usd FROM payments_view"


@pytest.fixture
def small_bank(small_view):
    """The small view plus the other tables of the tiny bank: the five the metrics use, and one
    they do not. Payments is already there."""
    small_view.execute("""
        CREATE TABLE bank.main.accounts (account_id VARCHAR, client_id VARCHAR);
        CREATE TABLE bank.main.clients (client_id VARCHAR, industry VARCHAR);
        CREATE TABLE bank.main.fees (payment_id VARCHAR, fee_amount DECIMAL(18,2));
        CREATE TABLE bank.main.fx_rates (date DATE, ccy_pair VARCHAR, rate DECIMAL(18,6));
        CREATE TABLE bank.main.ledger_entries (entry_id VARCHAR);
        INSERT INTO bank.main.fees VALUES ('P1', 2.50), ('P2', 4.00);
    """)
    return small_view


def checks(version, target):
    """The context the SQL check needs: only its version and allowed tables matter."""
    return AgentContext(version=version, text="", allowed_tables=allowed_tables(version, target))


# --- contexts --------------------------------------------------------------------


def test_v1_is_the_data_dictionary_without_metrics(semantic_model, small_bank, view_target):
    text = build_context(Version.V1, semantic_model, small_bank, view_target).text

    for table in BANK_TABLES:
        assert f"### bank.main.{table}\n" in text
    assert "- fee_amount DECIMAL(18,2)" in text
    assert "- client_type = segment: large_corp, mid_market or fi" in text  # column meanings
    assert "FROM BANK.MAIN.fx_rates" in text  # how usd_rates is built
    assert "- payments.client_account_id = accounts.account_id" in text  # the joins
    assert "ledger_entries" not in text  # not a table the metrics use
    assert "payments_view" not in text
    assert "## Metrics" not in text
    for metric in semantic_model.model.metrics:
        assert metric.description not in text
        assert metric.expression.sql not in text


def test_v2_is_v1_plus_the_metrics(semantic_model, small_bank, view_target):
    v1 = build_context(Version.V1, semantic_model, small_bank, view_target).text
    v2 = build_context(Version.V2, semantic_model, small_bank, view_target).text

    same_intro = v1.replace(DICTIONARY_INTRO[Version.V1], DICTIONARY_INTRO[Version.V2])
    assert v2.startswith(same_intro + "\n\n## Metrics\n\n")


def test_v2_adds_the_definitions_joins_and_verified_queries(
    semantic_model, small_bank, view_target
):
    text = build_context(Version.V2, semantic_model, small_bank, view_target).text

    assert table_context(small_bank) in text
    for metric in semantic_model.model.metrics:
        assert f"### {metric.name}\n" in text
        assert metric.description in text
        assert metric.expression.sql in text  # the formula on the tables, not the view column
        assert metric.ai_context.verified_query.strip() in text  # the model's, on the tables
        assert view_target.verified_queries[metric.name] not in text
    assert "- payments.client_account_id = accounts.account_id" in text
    assert "- client_type = segment:" in text  # the column descriptions, with their source
    assert "FROM BANK.MAIN.fx_rates" in text  # how usd_rates is built
    assert "payments_view" not in text


def test_model_verified_queries_are_the_signed_golden_totals(semantic_model):
    golden = load_golden(GOLDEN)

    for metric in semantic_model.model.metrics:
        query = golden[VERIFIED_GOLDEN_ID.format(metric=metric.name)]
        assert query.checked_by, f"{query.id} is not signed"
        assert metric.ai_context.verified_query.strip() == query.sql.strip()


def test_v3_context_is_the_view_targets(semantic_model, small_view, view_target):
    text = build_context(Version.V3, semantic_model, small_view, view_target).text

    assert text == semantic_context(semantic_model, view_target)
    for metric in semantic_model.model.metrics:
        assert view_target.verified_queries[metric.name] in text
        assert metric.ai_context.verified_query.strip() not in text  # not the tables' query


def test_version_labels():
    assert [v.label for v in Version] == [
        "v1_data_dictionary",
        "v2_definitions_as_text",
        "v3_compiled_view",
    ]


# --- SQL check per version ---------------------------------------------------------


@pytest.mark.parametrize("version", [Version.V1, Version.V2])
def test_v1_and_v2_read_the_bank_tables_not_the_view(semantic_model, view_target, version):
    context = checks(version, view_target)
    check_query(Query(metrics=["anything"], title="t", sql=BANK_SQL), semantic_model, context)

    with pytest.raises(CouldNotAnswerError, match=r"may only read bank\.main\.accounts"):
        check_query(Query(metrics=["fees"], title="t", sql=VIEW_SQL), semantic_model, context)
    with pytest.raises(CouldNotAnswerError, match=r"not bank\.main\.ledger_entries"):
        sql = "SELECT count(*) FROM bank.main.ledger_entries"
        check_query(Query(metrics=["fees"], title="t", sql=sql), semantic_model, context)


def test_v3_still_reads_only_the_view(semantic_model, view_target):
    context = checks(Version.V3, view_target)
    with pytest.raises(CouldNotAnswerError, match="may only read payments_view"):
        check_query(Query(metrics=["fees"], title="t", sql=BANK_SQL), semantic_model, context)


# --- ask() with v1 -----------------------------------------------------------------


def test_ask_with_v1_sends_the_dictionary_and_runs_sql_on_the_bank(
    semantic_model, small_bank, view_target
):
    sent = []

    def reply(messages, info):
        sent.append(info.instructions or "")
        tool = next(t.name for t in info.output_tools if t.name.endswith("Query"))
        arguments = {"metrics": ["fees"], "title": "Fees", "sql": BANK_SQL}
        return ModelResponse(parts=[ToolCallPart(tool, arguments)])

    context = build_context(Version.V1, semantic_model, small_bank, view_target)
    result = ask(
        "What were our fees?",
        model=semantic_model,
        connection=small_bank,
        llm=FunctionModel(reply),
        instructions="Test instructions.",
        today=date(2026, 7, 1),
        context=context,
    )

    assert context.text in sent[0]
    assert isinstance(result.outcome, Answer)
    assert [float(value) for (value,) in result.outcome.rows] == [6.5]
