"""Score each answer against the expected result, and each case for consistency."""

from __future__ import annotations

from evalkit.cases import Answer, AnswerScore, Case, CaseScore, Outcome, Table
from evalkit.compare import DEFAULT_TOLERANCE, tables_match


def score_answer(answer: Answer, expected: Table | None, tolerance: float) -> Outcome:
    """Correct, wrong figure, or no figure."""
    if expected is None:
        # Unclear or unanswerable: any reply without a figure is right; a figure is a wrong one.
        return Outcome.CORRECT if answer.table is None else Outcome.WRONG_FIGURE
    if answer.table is None:
        return Outcome.NO_FIGURE
    if tables_match(expected, answer.table, tolerance):
        return Outcome.CORRECT
    return Outcome.WRONG_FIGURE


def answers_agree(first: Answer, other: Answer, tolerance: float) -> bool:
    """Two answers agree if their tables match either way round, or they are the same kind."""
    if first.table is not None and other.table is not None:
        return tables_match(first.table, other.table, tolerance) or tables_match(
            other.table, first.table, tolerance
        )
    return first.table is None and other.table is None and first.kind == other.kind


def score_case(case: Case, tolerance: float = DEFAULT_TOLERANCE) -> CaseScore:
    answers = [
        AnswerScore(
            prompt=answer.prompt,
            style=answer.style,
            outcome=score_answer(answer, case.expected, tolerance),
            table=answer.table,
            kind=answer.kind,
            details=answer.details,
        )
        for answer in case.answers
    ]
    first = case.answers[0]
    return CaseScore(
        id=case.id,
        groups=case.groups,
        expected=case.expected,
        answers=answers,
        consistent=all(answers_agree(first, other, tolerance) for other in case.answers[1:]),
        consistent_and_correct=all(a.outcome is Outcome.CORRECT for a in answers),
    )
