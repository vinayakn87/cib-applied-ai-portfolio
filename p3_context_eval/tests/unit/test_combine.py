"""Combining the runs of the three versions into one comparison. Made-up runs, no LLM."""

import pytest

from evalkit import Answer, Case, score_case, write_report
from p3_context_eval.agent.context import Version
from p3_context_eval.evaluation.combine import check_comparable, latest_run, load_run, to_markdown
from p3_context_eval.evaluation.questions import Split

RIGHT, WRONG = [("2026-Q2", 30.5)], [("2026-Q2", 99.0)]
WORDINGS = [("Fees in Q2?", "plain"), ("Charges in Q2?", "synonym"), ("Commissions?", "everyday")]


def make_run(
    results, version, tables, unclear_kind="clarifying_question", stamp="20260101T000000Z"
):
    """One answerable fees question in three wordings, and one unclear question."""
    answers = [
        Answer(prompt=p, style=s, table=t) if t else Answer(prompt=p, style=s, kind="refusal")
        for (p, s), t in zip(WORDINGS, tables, strict=True)
    ]
    groups = {"version": version.label, "type": "answerable", "metric": "fees"}
    fees = Case(id="fees_q2", groups=groups, expected=RIGHT, answers=answers)
    unclear_answer = (
        Answer(prompt="Fees?", style="single", kind=unclear_kind)
        if unclear_kind
        else Answer(prompt="Fees?", style="single", table=RIGHT)
    )
    unclear = Case(
        id="unclear_fees",
        groups={"version": version.label, "type": "unclear"},
        expected=None,
        answers=[unclear_answer],
    )
    folder = results / f"reported_{version.label}_{stamp}"
    write_report([score_case(fees), score_case(unclear)], folder, title=f"run {version}", keys=[])
    return folder


@pytest.fixture
def runs(tmp_path):
    make_run(tmp_path, Version.V1, [WRONG, WRONG, None], unclear_kind=None)
    make_run(tmp_path, Version.V2, [RIGHT, RIGHT, WRONG])
    make_run(tmp_path, Version.V3, [WRONG, WRONG, WRONG], stamp="20250101T000000Z")  # older
    make_run(tmp_path, Version.V3, [RIGHT, RIGHT, RIGHT])
    return [load_run(latest_run(tmp_path, Split.REPORTED, version), version) for version in Version]


def test_the_latest_run_of_each_version_is_used(runs):
    assert [run.folder.name.split("_")[-1] for run in runs] == ["20260101T000000Z"] * 3


def test_no_run_gives_none(tmp_path):
    assert latest_run(tmp_path, Split.REPORTED, Version.V1) is None


def test_measures_are_side_by_side(runs):
    text = to_markdown(runs, Split.REPORTED)

    assert "| Measure | v1_data_dictionary | v2_definitions_as_text | v3_semantic_view |" in text
    assert (
        "| Accuracy: answers to answerable questions that match the golden output "
        "| 0 of 3 | 2 of 3 | 3 of 3 |"
    ) in text
    assert (
        "| Consistency: answerable questions whose three wordings agree "
        "| 0 of 1 | 0 of 1 | 1 of 1 |"
    ) in text
    # v1: two wrong figures on the answerable question and a figure for the unclear one
    assert "| Confident wrong figures, all questions | 3 | 1 | 0 |" in text
    assert "| Answerable questions answered without a figure | 1 | 0 | 0 |" in text
    assert "| Unclear questions handled without a figure | 0 of 1 | 1 of 1 | 1 of 1 |" in text
    assert "| fees | 0 of 3 | 2 of 3 | 3 of 3 |" in text
    assert "| everyday | 0 of 1 | 0 of 1 | 1 of 1 |" in text
    assert "| clarifying_question | 0 | 1 | 1 |" in text
    assert "| refusal | 1 | 0 | 0 |" in text


def test_runs_with_other_questions_cannot_be_compared(tmp_path, runs):
    other = load_run(make_run(tmp_path / "other", Version.V1, [RIGHT, RIGHT, RIGHT]), Version.V1)
    other.scores[0].answers[0] = other.scores[0].answers[0].model_copy(update={"prompt": "Other?"})

    with pytest.raises(ValueError, match="asked other questions"):
        check_comparable([runs[2], other])
