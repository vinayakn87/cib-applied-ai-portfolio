"""Checks the LLM's SQL before it runs, using DuckDB's own parser.

The parser turns a SELECT into a tree, and refuses any other statement. The check reads every
table from that tree, so it also sees tables inside subqueries, joins and WITH blocks.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import duckdb

from p3_context_eval.agent.context import AgentContext, Version
from p3_context_eval.agent.schemas import CouldNotAnswerError, Query
from p3_context_eval.semantic.schemas import SemanticModel
from p3_context_eval.semantic.views import metric_column

# Other sources are functions such as read_csv('file'), typed-in VALUES and DESCRIBE.
ALLOWED_SOURCES = {"BASE_TABLE", "SUBQUERY", "JOIN", "EMPTY"}


def check_query(query: Query, model: SemanticModel, context: AgentContext) -> None:
    """Raise ``CouldNotAnswerError`` unless the SQL is safe and uses the metrics it names.

    - It is one SELECT statement that reads only the tables of its version: the compiled view
      for v3, the original bank tables for v1 and v2.
    - v3 only: ``query.metrics`` are exactly the metrics whose columns are in the SQL. The
      definitions shown to the user come from that list, so they have to describe the figure.
      v1 and v2 have no metric columns, so their list is recorded but cannot be checked.
    """
    nodes = list(_nodes(_parse(query.sql)))
    _check_tables(nodes, set(context.allowed_tables))
    if context.version is Version.V3:
        _check_metrics(nodes, query.metrics, model)


def _parse(sql: str) -> dict[str, Any]:
    with duckdb.connect() as connection:  # parsing needs no data
        (text,) = connection.execute("SELECT json_serialize_sql(?::VARCHAR)", [sql]).fetchone()
    parsed = json.loads(text)
    if parsed["error"]:
        raise CouldNotAnswerError(f"The SQL is not a valid SELECT: {parsed['error_message']}")
    if len(parsed["statements"]) != 1:
        raise CouldNotAnswerError("The SQL must be exactly one statement")
    return parsed["statements"][0]


def _nodes(tree: Any) -> Iterator[dict[str, Any]]:
    """Every object in the tree, at any depth."""
    if isinstance(tree, dict):
        yield tree
        tree = list(tree.values())
    if isinstance(tree, list):
        for item in tree:
            yield from _nodes(item)


def _check_tables(nodes: list[dict[str, Any]], allowed: set[str]) -> None:
    names = ", ".join(sorted(allowed))
    with_blocks = {
        entry["key"].lower()
        for node in nodes
        if "cte_map" in node
        for entry in node["cte_map"]["map"]
    }
    if own := allowed & with_blocks:
        raise CouldNotAnswerError(f"The SQL defines its own {', '.join(sorted(own))}")

    tables = set()
    for node in nodes:
        # Only a table source has a type and an alias but no expression class.
        if "type" not in node or "alias" not in node or "class" in node:
            continue
        if node["type"] not in ALLOWED_SOURCES:
            raise CouldNotAnswerError(f"The SQL may only read {names}, not {node['type']}")
        if node["type"] == "BASE_TABLE":
            parts = (node["catalog_name"], node["schema_name"], node["table_name"])
            tables.add(".".join(part for part in parts if part).lower())

    if other := tables - with_blocks - allowed:
        raise CouldNotAnswerError(f"The SQL may only read {names}, not {', '.join(sorted(other))}")
    if not tables & allowed:
        raise CouldNotAnswerError(f"The SQL does not read {names}")


def _check_metrics(nodes: list[dict[str, Any]], named: list[str], model: SemanticModel) -> None:
    metrics = {metric_column(metric): metric.name for metric in model.model.metrics}
    if unknown := set(named) - set(metrics.values()):
        raise CouldNotAnswerError(f"There is no metric called {', '.join(sorted(unknown))}")

    columns = {node["column_names"][-1].lower() for node in nodes if "column_names" in node}
    used = {name for column, name in metrics.items() if column in columns}
    if used != set(named):
        raise CouldNotAnswerError(
            f"The SQL uses {', '.join(sorted(used)) or 'no metric'}, "
            f"but the reply names {', '.join(sorted(set(named)))}"
        )
