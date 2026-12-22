"""What evalkit scores: cases with an expected result and one answer per wording."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Cell = str | bool | int | float | Decimal | date | datetime | None
Table = list[tuple[Cell, ...]]  # rows of a query result, without column names


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Answer(Frozen):
    """One reply from the system under test: a table of figures, or a kind of reply without one."""

    prompt: str
    style: str = ""  # how the prompt was worded, such as "plain" or "everyday"
    table: Table | None = None
    kind: str | None = None  # without a table: "refusal", "clarifying_question", ...
    details: dict[str, Any] = Field(default_factory=dict)  # kept in the report, not scored

    @model_validator(mode="after")
    def _table_or_kind(self) -> Self:
        if (self.table is None) == (self.kind is None):
            raise ValueError("an answer has either a table or a kind, not both")
        return self


class Case(Frozen):
    """One question, asked one or more ways."""

    id: str
    groups: dict[str, str]  # labels the report counts by, such as {"metric": "fees"}
    expected: Table | None  # None: the right reply is one without a figure
    answers: list[Answer] = Field(min_length=1)


class Outcome(StrEnum):
    CORRECT = "correct"
    WRONG_FIGURE = "wrong_figure"  # a figure that does not match, or any figure when none is right
    NO_FIGURE = "no_figure"  # no figure when one was expected


class AnswerScore(Frozen):
    prompt: str
    style: str
    outcome: Outcome
    table: Table | None
    kind: str | None
    details: dict[str, Any]


class CaseScore(Frozen):
    id: str
    groups: dict[str, str]
    expected: Table | None
    answers: list[AnswerScore]
    consistent: bool  # every answer agrees with the first one
    consistent_and_correct: bool  # every answer is correct
