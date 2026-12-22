"""The signed golden queries: the expected answers, and v2's verified queries on the bank tables."""

from __future__ import annotations

from pathlib import Path

from p3_context_eval.semantic.schemas import SemanticModel, Strict
from shared.config import load_typed_config

# v2 gets, for each metric, the golden query of its "total last quarter" question: the same
# query as v3's verified query, written for the original tables. Those questions are tuning ones.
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


def verified_queries(golden: dict[str, GoldenQuery], model: SemanticModel) -> dict[str, str]:
    """v2's verified query for each metric, from its signed golden query."""
    queries = {}
    for metric in model.model.metrics:
        query = golden[VERIFIED_GOLDEN_ID.format(metric=metric.name)]
        if not query.checked_by:
            raise ValueError(f"golden query {query.id} is not signed, so it cannot be verified")
        queries[metric.name] = query.sql
    return queries
