"""The evaluation question set: questions/questions.yaml, validated on load."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from p3_context_eval.semantic.schemas import Strict
from shared.config import load_typed_config

ANSWERABLE_WORDINGS = 3


class QuestionType(StrEnum):
    ANSWERABLE = "answerable"
    UNCLEAR = "unclear"
    UNANSWERABLE = "unanswerable"


class Split(StrEnum):
    TUNING = "tuning"
    REPORTED = "reported"


class EvalQuestion(Strict):
    id: str = Field(min_length=1)
    type: QuestionType
    wordings: list[str] = Field(min_length=1)
    metrics: list[str] = Field(default_factory=list)  # answerable only; the first decides balance
    golden: str | None = None  # answerable only: id of a golden query
    expected: str | None = None  # unclear and unanswerable only: what the reply must address
    in_context: bool = False  # the LLM has seen a wording, so it can only be used for tuning
    split: Split | None = None  # None until the split is assigned

    @model_validator(mode="after")
    def _fields_match_type(self) -> Self:
        if self.type is QuestionType.ANSWERABLE:
            if len(self.wordings) != ANSWERABLE_WORDINGS:
                raise ValueError(f"{self.id}: needs {ANSWERABLE_WORDINGS} wordings")
            if not self.metrics or self.golden is None or self.expected is not None:
                raise ValueError(f"{self.id}: needs metrics and golden, and no expected")
        else:
            if len(self.wordings) != 1:
                raise ValueError(f"{self.id}: needs exactly one wording")
            if self.metrics or self.golden is not None or self.expected is None:
                raise ValueError(f"{self.id}: needs expected, and no metrics or golden")
        if self.in_context and self.split is Split.REPORTED:
            raise ValueError(f"{self.id}: the LLM has seen it, so it cannot be reported")
        return self


class QuestionSet(Strict):
    questions: list[EvalQuestion]

    @model_validator(mode="after")
    def _ids_and_wordings_are_unique(self) -> Self:
        for label, values in (
            ("id", [q.id for q in self.questions]),
            ("wording", [w.casefold() for q in self.questions for w in q.wordings]),
            ("golden", [q.golden for q in self.questions if q.golden]),
        ):
            repeated = sorted({v for v in values if values.count(v) > 1})
            if repeated:
                raise ValueError(f"repeated {label}: {repeated}")
        return self

    def of_type(self, question_type: QuestionType) -> list[EvalQuestion]:
        return [q for q in self.questions if q.type is question_type]


def load_questions(path: Path) -> QuestionSet:
    return load_typed_config(QuestionSet, path)
