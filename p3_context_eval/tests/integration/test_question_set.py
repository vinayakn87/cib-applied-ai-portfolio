"""Every golden answer the evaluation scores against has figures, on the full synthetic bank."""

from pathlib import Path

import pytest

from p3_context_eval.config import P3Config
from p3_context_eval.evaluation.questions import QuestionType, load_questions
from p3_context_eval.semantic.database import connect
from shared.config import load_typed_config, read_yaml

ROOT = Path(__file__).parents[3]
CONFIG = load_typed_config(P3Config, ROOT / "p3_context_eval" / "configs" / "base.yaml")
GOLDEN_SQL = {
    question["id"]: question["sql"]
    for path in (ROOT / "p3_context_eval" / "golden").glob("*.yaml")
    for question in read_yaml(path)["questions"]
}
ANSWERABLE = load_questions(ROOT / CONFIG.questions_file).of_type(QuestionType.ANSWERABLE)


@pytest.fixture(scope="module")
def full_bank():
    if not (ROOT / CONFIG.bank_db).exists():
        pytest.skip("the full bank is missing: run `uv run task data`")
    return connect(ROOT / CONFIG.bank_db)


@pytest.mark.parametrize("question", ANSWERABLE, ids=lambda question: question.id)
def test_golden_answer_has_figures(full_bank, question):
    rows = full_bank.execute(GOLDEN_SQL[question.golden]).fetchall()

    assert rows
    assert all(value is not None for row in rows for value in row)
