"""Scoring answers and cases, and counting the scores."""

import json

import pytest
from pydantic import ValidationError

from evalkit import Answer, Case, Outcome, count, score_case, write_report

FIGURE = [(11145.15,)]


def figure(value, style=""):
    return Answer(prompt=f"asked {style}", style=style, table=[(value,)])


def no_figure(kind, style=""):
    return Answer(prompt=f"asked {style}", style=style, kind=kind)


@pytest.mark.parametrize(
    ("expected", "answer", "outcome"),
    [
        (FIGURE, figure(11145.15), Outcome.CORRECT),
        (FIGURE, figure(9210.40), Outcome.WRONG_FIGURE),
        (FIGURE, no_figure("refusal"), Outcome.NO_FIGURE),
        (None, no_figure("clarifying_question"), Outcome.CORRECT),
        (None, no_figure("could_not_answer"), Outcome.CORRECT),
        (None, figure(11145.15), Outcome.WRONG_FIGURE),  # any figure is wrong when none is right
    ],
)
def test_each_outcome(expected, answer, outcome):
    case = Case(id="q", groups={}, expected=expected, answers=[answer])
    assert score_case(case).answers[0].outcome is outcome


def test_wordings_that_agree_on_a_wrong_figure_are_consistent_but_not_correct():
    answers = [figure(9210.40, s) for s in ("plain", "synonym", "everyday")]
    score = score_case(Case(id="q", groups={}, expected=FIGURE, answers=answers))
    assert score.consistent
    assert not score.consistent_and_correct


def test_one_wording_that_differs_makes_the_case_inconsistent():
    answers = [figure(11145.15), figure(11145.15), figure(9210.40)]
    score = score_case(Case(id="q", groups={}, expected=FIGURE, answers=answers))
    assert not score.consistent
    assert [a.outcome for a in score.answers] == [Outcome.CORRECT] * 2 + [Outcome.WRONG_FIGURE]


def test_different_kinds_of_reply_without_a_figure_do_not_agree():
    answers = [no_figure("refusal"), no_figure("clarifying_question")]
    assert not score_case(Case(id="q", groups={}, expected=None, answers=answers)).consistent


def test_an_answer_has_a_table_or_a_kind():
    with pytest.raises(ValidationError, match="either a table or a kind"):
        Answer(prompt="p")
    with pytest.raises(ValidationError, match="either a table or a kind"):
        Answer(prompt="p", table=FIGURE, kind="refusal")


@pytest.fixture
def scores():
    fees = Case(
        id="fees_q",
        groups={"metric": "fees", "type": "answerable"},
        expected=FIGURE,
        answers=[figure(11145.15, "plain"), figure(11145.15, "synonym"), figure(1.0, "everyday")],
    )
    unclear = Case(
        id="unclear_q",
        groups={"type": "unclear"},
        expected=None,
        answers=[no_figure("clarifying_question", "plain")],
    )
    return [score_case(fees), score_case(unclear)]


def test_counts_overall_per_group_and_per_style(scores):
    overall = count(scores)["all"]
    assert (overall.answers, overall.correct) == (4, 3)
    assert (overall.wrong_figure, overall.no_figure) == (1, 0)
    assert overall.kinds == {"clarifying_question": 1}
    assert (overall.cases, overall.consistent) == (1, 0)  # only the fees case has 3 wordings

    by_metric = count(scores, "metric")
    assert by_metric["fees"].correct == 2 and by_metric["-"].correct == 1

    by_style = count(scores, "style")
    assert by_style["everyday"].wrong_figure == 1
    assert by_style["plain"].answers == 2 and by_style["plain"].cases == 0


def test_write_report(scores, tmp_path):
    write_report(scores, tmp_path, title="Test run", keys=["type", "style"])

    data = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert data["overall"]["correct"] == 3
    assert [case["id"] for case in data["cases"]] == ["fees_q", "unclear_q"]
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "## By type" in report and "## By style" in report
    assert "| answerable | 3 | 2 | 1 | 0 | - | 0 of 1 | 0 of 1 |" in report
