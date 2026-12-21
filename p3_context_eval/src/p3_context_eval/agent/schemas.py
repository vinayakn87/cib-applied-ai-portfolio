"""What the LLM may reply, and what the user gets back.

The LLM picks one of three replies: ``Query``, ``ClarifyingQuestion`` or ``Refusal``. Pydantic AI
sends it these classes as JSON schemas, so their docstrings and field descriptions are part of
the prompt. It never sees the figures: code runs the query and builds the ``Answer``.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from p3_context_eval.semantic.schemas import Strict
from shared.llm import TokenUsage

Cell = str | bool | int | float | Decimal | date | datetime | None

# --- written by the LLM -------------------------------------------------------


class Query(Strict):
    """Answer the question with one SQL query."""

    metrics: list[str] = Field(min_length=1, description="Names of every metric the SQL uses")
    title: str = Field(
        min_length=1,
        description="What the result shows and for which period, without any figures from it",
    )
    sql: str = Field(min_length=1, description="One SELECT statement")


class ClarifyingQuestion(Strict):
    """Ask the user something, because the question can be read in more than one way."""

    question: str = Field(min_length=1, description="One short question that offers the options")


class Refusal(Strict):
    """Say that the question cannot be answered from this data."""

    reason: str = Field(min_length=1, description="Why not, and what can be answered instead")


# --- built by code ------------------------------------------------------------


class CouldNotAnswerError(Exception):
    """The LLM's query was rejected, failed or found nothing. The message is for the user."""


class MetricUsed(Strict):
    name: str
    definition: str
    version: int
    status: str
    owner: str
    unit: str | None


class Answer(Strict):
    title: str
    columns: list[str]
    rows: list[tuple[Cell, ...]]
    metrics: list[MetricUsed]
    sql: str
    data_to: date  # last booking date in the data


class CouldNotAnswer(Strict):
    reason: str
    sql: str | None = None


class Result(Strict):
    """Everything about one question, which is also what gets logged."""

    question: str
    outcome: Answer | ClarifyingQuestion | Refusal | CouldNotAnswer
    usage: TokenUsage | None = None  # None if the LLM's reply could not be read
