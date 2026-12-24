"""The evaluation run end to end: questions, ask(), evalkit scores and the report. No real LLM."""

import functools
from datetime import date
from pathlib import Path

from pydantic_ai.messages import ModelResponse, ToolCallPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel

from evalkit import Outcome, score_case, write_report
from p3_context_eval.agent.agent import ask
from p3_context_eval.agent.context import Version, build_context
from p3_context_eval.evaluation.golden import load_golden
from p3_context_eval.evaluation.questions import EvalQuestion, QuestionType, Split
from p3_context_eval.evaluation.run import run_cases, unsigned

PROJECT = Path(__file__).parents[2]
Q2_FEES = "SELECT SUM(fees_usd) AS fees_usd FROM payments_view WHERE booking_quarter = '2026-Q2'"
Q1_FEES = Q2_FEES.replace("2026-Q2", "2026-Q1")

FEES = EvalQuestion(
    id="fees_q2",
    type=QuestionType.ANSWERABLE,
    metrics=["fees"],
    golden="fees_golden",
    wordings=["Fees in Q2 2026?", "Charges in Q2 2026?", "Commissions last quarter?"],
)
UNCLEAR = EvalQuestion(
    id="unclear_fees",
    type=QuestionType.UNCLEAR,
    expected="asks which period",
    wordings=["What were our fees?"],
)
GOLDEN_SQL = {
    "fees_golden": "SELECT ROUND(SUM(fees_usd), 2) FROM payments_view "
    "WHERE booking_quarter = '2026-Q2'"
}

# The fake LLM's reply to each prompt. The everyday wording gets the wrong quarter.
REPLIES = {
    "Fees in Q2 2026?": ("Query", {"metrics": ["fees"], "title": "Fees, Q2 2026", "sql": Q2_FEES}),
    "Charges in Q2 2026?": ("Query", {"metrics": ["fees"], "title": "Fees, Q2", "sql": Q2_FEES}),
    "Commissions last quarter?": ("Query", {"metrics": ["fees"], "title": "Q1", "sql": Q1_FEES}),
    "What were our fees?": ("ClarifyingQuestion", {"question": "For which period?"}),
}


def reply(messages, info):
    prompt = next(p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart))
    name, arguments = REPLIES[prompt]
    tool = next(t.name for t in info.output_tools if t.name.endswith(name))
    return ModelResponse(parts=[ToolCallPart(tool, arguments)])


def test_a_run_scores_every_wording_and_writes_the_report(
    semantic_model, small_view, view_target, tmp_path
):
    ask_one = functools.partial(
        ask,
        model=semantic_model,
        connection=small_view,
        llm=FunctionModel(reply),
        instructions="Test instructions.",
        today=date(2026, 7, 1),
        context=build_context(Version.V3, semantic_model, small_view, view_target),
    )

    cases = run_cases([FEES, UNCLEAR], GOLDEN_SQL, ask_one, small_view, Version.V3)
    scores = [score_case(case) for case in cases]
    write_report(scores, tmp_path, title="Test run", keys=["type", "style"])

    fees, unclear = scores
    assert fees.expected == [(30.5,)]
    assert [a.outcome for a in fees.answers] == [Outcome.CORRECT] * 2 + [Outcome.WRONG_FIGURE]
    assert [a.style for a in fees.answers] == ["plain", "synonym", "everyday"]
    assert fees.answers[2].details["sql"] == Q1_FEES
    assert not fees.consistent
    assert fees.groups == {"version": "v3_compiled_view", "type": "answerable", "metric": "fees"}
    assert unclear.answers[0].outcome is Outcome.CORRECT
    assert unclear.answers[0].kind == "clarifying_question"
    assert (tmp_path / "report.md").exists()


def test_every_golden_query_loads_and_is_signed():
    golden = load_golden(PROJECT / "golden")
    assert len(golden) == 40
    assert unsigned([FEES.model_copy(update={"golden": gid}) for gid in golden], golden) == []


def test_unsigned_golden_queries_are_listed():
    golden = load_golden(PROJECT / "golden")
    some_id = next(iter(golden))
    golden[some_id] = golden[some_id].model_copy(update={"checked_by": None})
    question = FEES.model_copy(update={"golden": some_id, "split": Split.REPORTED})
    assert unsigned([question], golden) == [some_id]
