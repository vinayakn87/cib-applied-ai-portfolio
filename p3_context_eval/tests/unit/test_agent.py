"""ask() and its instructions. The LLM is a fake that gives a fixed reply, so this runs offline."""

from datetime import date

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from p3_context_eval.agent.agent import INSTRUCTIONS_FILE, ask, load_instructions
from p3_context_eval.agent.context import Version, build_context, semantic_context
from p3_context_eval.agent.schemas import Answer, ClarifyingQuestion, CouldNotAnswer, Refusal
from p3_context_eval.semantic.views import metric_column

QUESTION = "What were our fees by sector last quarter?"
SQL = (
    "SELECT sector, SUM(fees_usd) AS fees_usd FROM payments_view "
    "WHERE booking_quarter = '2026-Q2' GROUP BY sector ORDER BY sector"
)


def query(sql=SQL, metrics=("fees",)):
    return "Query", {"metrics": list(metrics), "title": "Fees by sector, Q2 2026", "sql": sql}


class FakeLLM:
    """Replies with one of the three shapes and remembers what it was sent."""

    def __init__(self, name, arguments):
        self.reply, self.calls = (name, arguments), []
        self.model = FunctionModel(self.respond)

    def respond(self, messages, info):
        self.calls.append((str(messages), info.instructions or ""))
        name, arguments = self.reply
        tools = [tool.name for tool in info.output_tools if tool.name.endswith(name)]
        assert tools, f"output_type must include {name}"
        return ModelResponse(parts=[ToolCallPart(tools[0], arguments)])


@pytest.fixture
def ask_with(semantic_model, small_view, view_target):
    def run(llm):
        return ask(
            QUESTION,
            model=semantic_model,
            connection=small_view,
            llm=llm.model,
            instructions="Follow these test instructions.",
            today=date(2026, 7, 1),
            context=build_context(Version.V3, semantic_model, small_view, view_target),
        )

    return run


def test_query_is_run_and_explained(ask_with):
    result = ask_with(FakeLLM(*query()))

    assert result.question == QUESTION
    assert isinstance(result.outcome, Answer)
    assert result.outcome.rows == [("energy", 10.0), ("retail", 20.5)]
    assert result.outcome.sql == SQL
    assert [metric.name for metric in result.outcome.metrics] == ["fees"]
    assert result.usage.output_tokens > 0


def test_llm_gets_the_question_instructions_semantic_model_and_date(
    ask_with, semantic_model, view_target
):
    llm = FakeLLM(*query())
    ask_with(llm)
    ((messages, instructions),) = llm.calls

    assert QUESTION in messages
    assert "Follow these test instructions." in instructions
    assert semantic_context(semantic_model, view_target) in instructions
    assert "2026-07-01" in instructions or "1 July 2026" in instructions


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("ClarifyingQuestion", {"question": "Which period?"}, ClarifyingQuestion),
        ("Refusal", {"reason": "Costs are not in the data."}, Refusal),
    ],
)
def test_other_replies_are_passed_on(ask_with, name, arguments, expected):
    result = ask_with(FakeLLM(name, arguments))

    assert result.outcome == expected(**arguments)
    assert result.usage is not None


def test_rejected_sql_is_never_run(ask_with, small_view):
    sql = "DROP TABLE payments_view"
    result = ask_with(FakeLLM(*query(sql)))

    assert isinstance(result.outcome, CouldNotAnswer)
    assert result.outcome.sql == sql
    assert result.usage is not None
    assert small_view.execute("SELECT count(*) FROM payments_view").fetchone() == (4,)


def test_sql_that_fails_gives_a_reason(ask_with):
    result = ask_with(FakeLLM(*query("SELECT SUM(fees_usd), region FROM payments_view")))

    assert isinstance(result.outcome, CouldNotAnswer)
    assert "region" in result.outcome.reason


def test_unreadable_reply_gives_a_reason_after_one_call(ask_with):
    llm = FakeLLM("Query", {"answer": "About 30 dollars"})
    result = ask_with(llm)

    assert isinstance(result.outcome, CouldNotAnswer)
    assert result.outcome.reason
    assert len(llm.calls) == 1


def test_instructions_are_written():
    assert len(load_instructions().split()) > 50


def test_instructions_do_not_depend_on_the_view(semantic_model, view_target):
    """The two baseline versions will use the same instructions on the original tables."""
    text = INSTRUCTIONS_FILE.read_text(encoding="utf-8").split("-->", 1)[-1]
    columns = [
        metric_column(metric)
        for metric in semantic_model.model.metrics
        if metric.attributes["unit"]
    ]

    assert [name for name in (view_target.view, *columns) if name in text] == []
