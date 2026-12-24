"""The signed golden queries: the expected answer to each answerable question."""

from __future__ import annotations

from pathlib import Path

from p3_context_eval.semantic.schemas import Strict
from shared.config import load_typed_config

# Each card's verified query is the golden query of its metric's "total last quarter" question,
# which is a tuning question. A test keeps the two the same.
VERIFIED_GOLDEN_ID = "{metric}_total_last_quarter"


class GoldenQuery(Strict):
    id: str
    question: str
    checked_by: str | None = None
    sql: str


class GoldenFile(Strict):
    questions: list[GoldenQuery]


def load_golden(folder: Path) -> dict[str, GoldenQuery]:
    return {
        query.id: query
        for path in sorted(folder.glob("*.yaml"))
        for query in load_typed_config(GoldenFile, path).questions
    }
