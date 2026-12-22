"""The split in the question file is the one the seed gives, with the promised counts."""

from collections import Counter
from pathlib import Path

import pytest

from p3_context_eval.config import P3Config
from p3_context_eval.evaluation.questions import (
    EvalQuestion,
    QuestionSet,
    QuestionType,
    Split,
    load_questions,
)
from p3_context_eval.evaluation.split import assign_split, group_of
from shared.config import load_typed_config

PROJECT = Path(__file__).parents[2]
CONFIG = load_typed_config(P3Config, PROJECT / "configs" / "base.yaml")
QUESTIONS = load_questions(PROJECT / "questions" / "questions.yaml")


def test_file_has_the_split_the_seed_gives():
    expected = assign_split(QUESTIONS, CONFIG.split.tuning, CONFIG.split.seed)
    assert {q.id: q.split for q in QUESTIONS.questions} == expected


def test_counts_per_type_and_split():
    counts = Counter((q.type, q.split) for q in QUESTIONS.questions)
    assert counts == {
        (QuestionType.ANSWERABLE, Split.TUNING): 14,
        (QuestionType.ANSWERABLE, Split.REPORTED): 26,
        (QuestionType.UNCLEAR, Split.TUNING): 3,
        (QuestionType.UNCLEAR, Split.REPORTED): 7,
        (QuestionType.UNANSWERABLE, Split.TUNING): 3,
        (QuestionType.UNANSWERABLE, Split.REPORTED): 7,
    }


def test_tuning_count_per_group_is_the_configured_one():
    tuning = Counter(group_of(q) for q in QUESTIONS.questions if q.split is Split.TUNING)
    assert tuning == CONFIG.split.tuning


def test_questions_the_llm_has_seen_are_tuning():
    seen = [q for q in QUESTIONS.questions if q.in_context]
    assert seen
    assert all(q.split is Split.TUNING for q in seen)


def question(qid: str, metric: str, in_context: bool = False) -> EvalQuestion:
    return EvalQuestion(
        id=qid,
        type=QuestionType.ANSWERABLE,
        wordings=[f"{qid} one", f"{qid} two", f"{qid} three"],
        metrics=[metric],
        golden=qid,
        in_context=in_context,
    )


SMALL = QuestionSet(
    questions=[question(f"{m}_{i}", m, in_context=(i == 0)) for m in "ab" for i in range(4)]
)


def test_same_seed_same_split_and_seen_questions_go_to_tuning():
    first = assign_split(SMALL, {"a": 2, "b": 1}, seed=1)
    assert first == assign_split(SMALL, {"a": 2, "b": 1}, seed=1)
    assert first["a_0"] is Split.TUNING and first["b_0"] is Split.TUNING
    assert sum(split is Split.TUNING for split in first.values()) == 3


@pytest.mark.parametrize(
    ("tuning", "message"),
    [({"a": 2, "b": 0}, "in_context"), ({"a": 2}, "tuning counts are for")],
)
def test_bad_tuning_counts_are_an_error(tuning, message):
    with pytest.raises(ValueError, match=message):
        assign_split(SMALL, tuning, seed=1)
