"""The question set has the shape the problem statement promises, and nothing leaks into it."""

import re
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from p3_context_eval.agent.agent import INSTRUCTIONS_FILE
from p3_context_eval.evaluation.questions import (
    EvalQuestion,
    QuestionSet,
    QuestionType,
    load_questions,
)
from shared.config import read_yaml

PROJECT = Path(__file__).parents[2]
QUESTIONS = load_questions(PROJECT / "questions" / "questions.yaml")
GOLDEN_IDS = {
    question["id"]
    for path in (PROJECT / "golden").glob("*.yaml")
    for question in read_yaml(path)["questions"]
}


def normal(text: str) -> str:
    return " ".join(text.casefold().rstrip("?. ").split())


def test_counts_per_type():
    counts = Counter(q.type for q in QUESTIONS.questions)
    assert counts == {
        QuestionType.ANSWERABLE: 40,
        QuestionType.UNCLEAR: 10,
        QuestionType.UNANSWERABLE: 10,
    }


def test_answerable_questions_cover_every_metric_equally(semantic_model):
    names = {metric.name for metric in semantic_model.model.metrics}
    answerable = QUESTIONS.of_type(QuestionType.ANSWERABLE)

    assert {m for q in answerable for m in q.metrics} <= names
    assert Counter(q.metrics[0] for q in answerable) == dict.fromkeys(names, 8)


def test_wordings_the_llm_has_seen_are_marked(semantic_model):
    """A card example, verified query or instructions example can only be used for tuning."""
    seen = {normal(e) for m in semantic_model.model.metrics for e in m.ai_context.examples}
    seen |= {normal(e) for e in re.findall(r'"([^"]+)"', INSTRUCTIONS_FILE.read_text("utf-8"))}

    unmarked = [
        q.id
        for q in QUESTIONS.questions
        if not q.in_context and any(normal(w) in seen for w in q.wordings)
    ]
    assert unmarked == []


def test_every_answerable_question_has_a_golden_query():
    missing = [q.golden for q in QUESTIONS.of_type(QuestionType.ANSWERABLE)]
    assert [g for g in missing if g not in GOLDEN_IDS] == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"wordings": ["Only one?"]}, "needs 3 wordings"),
        ({"golden": None}, "needs metrics and golden"),
        ({"in_context": True, "split": "reported"}, "cannot be reported"),
        ({"type": "unclear", "wordings": ["Which?"]}, "needs expected"),
    ],
)
def test_a_badly_formed_question_is_rejected(changes, message):
    good = {
        "id": "q",
        "type": "answerable",
        "metrics": ["fees"],
        "golden": "g",
        "wordings": ["a?", "b?", "c?"],
    }
    with pytest.raises(ValidationError, match=message):
        EvalQuestion.model_validate(good | changes)


def test_a_repeated_wording_is_rejected():
    question = {"type": "unclear", "expected": "a period", "wordings": ["What were our fees?"]}
    with pytest.raises(ValidationError, match="repeated wording"):
        QuestionSet.model_validate({"questions": [question | {"id": "a"}, question | {"id": "b"}]})
