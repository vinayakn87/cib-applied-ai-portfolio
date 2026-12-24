"""The DuckDB view target: turns the portable semantic model into one view for this demo (v3).

Everything specific to the view comes from the target file (``ViewTarget``): its name, the
dataset its rows come from, and its verified queries. The metric columns are named by a fixed
rule, ``column_name``. None of this is written into the semantic model.
"""

from __future__ import annotations

import re
from pathlib import Path

from p3_context_eval.semantic.schemas import (
    Dataset,
    Metric,
    SemanticModel,
    ViewTarget,
    aggregate,
)
from shared.config import load_typed_config


def load_view_target(path: Path) -> ViewTarget:
    return load_typed_config(ViewTarget, path)


def column_name(name: str, unit: str | None) -> str:
    """Name of a metric's column in the view, for example ``fees_usd``, or ``payment_count``."""
    return f"{name}_{unit.lower()}" if unit else name


def metric_column(metric: Metric) -> str:
    return column_name(metric.name, metric.attributes["unit"])


def source_sql(dataset: Dataset) -> str:
    """What to put after FROM: a table name as it is, or a query in brackets."""
    source = dataset.source.strip()
    is_query = source.upper().startswith(("SELECT", "WITH"))
    return f"({source})" if is_query else source


def check_target(model: SemanticModel, target: ViewTarget) -> None:
    """The target must fit the model: its base, its column names and one query per metric."""
    ossie = model.model
    if ossie.relationships and (root := ossie.relationships[0].from_) != target.base:
        raise ValueError(f"the view's base must be {root}, where the joins start")
    if target.base not in {d.name for d in ossie.datasets}:
        raise ValueError(f"the view's base {target.base} is not a dataset")

    columns = [f.name for d in ossie.datasets for f in d.fields if f.dimension]
    columns += [metric_column(m) for m in ossie.metrics]
    if len(columns) != len(set(columns)):
        raise ValueError("the view's columns must have unique names")

    if (names := set(target.verified_queries)) != (metrics := {m.name for m in ossie.metrics}):
        raise ValueError(f"the view needs one verified query per metric: {sorted(names ^ metrics)}")
    for metric in ossie.metrics:
        _check_verified_query(metric, target)


def _check_verified_query(metric: Metric, target: ViewTarget) -> None:
    """The query must read the view and use the metric's column with its aggregation."""

    def normalise(sql: str) -> str:
        return re.sub(r"\s+", "", sql).lower()

    query = normalise(target.verified_queries[metric.name])
    formula = aggregate(metric.attributes["aggregation"], metric_column(metric))
    for needed in (formula, f"from {target.view}"):
        if normalise(needed) not in query:
            raise ValueError(
                f"{metric.name}: the view's verified query must use {formula} "
                f"and read from {target.view}"
            )


def view_sql(model: SemanticModel, target: ViewTarget) -> str:
    """One ``CREATE OR REPLACE VIEW`` statement with one row per row of the base dataset.

    The view has a column for every field with a ``dimension``, then one column per metric
    with the metric's value for that row (``metric.row_value AS column_name``).

    For a model with payments, fees and the fees metric, the result looks like this:

        CREATE OR REPLACE VIEW payments_view AS
        WITH payments AS (
            SELECT payment_id AS payment_id, ... FROM bank.main.payments
        ),
        fees AS (
            SELECT payment_id AS payment_id, fee_amount AS fee_amount FROM bank.main.fees
        )
        SELECT payments.payment_id, ..., fees.fee_amount * ... AS fees_usd
        FROM payments
        LEFT JOIN fees ON payments.payment_id = fees.payment_id
    """
    check_target(model, target)
    ossie = model.model

    blocks = []
    for dataset in ossie.datasets:
        fields = ",\n        ".join(f"{f.expression.sql} AS {f.name}" for f in dataset.fields)
        blocks.append(
            f"{dataset.name} AS (\n    SELECT\n        {fields}\n    FROM {source_sql(dataset)}\n)"
        )

    columns = [f"{d.name}.{f.name}" for d in ossie.datasets for f in d.fields if f.dimension]
    columns += [f"{metric.row_value} AS {metric_column(metric)}" for metric in ossie.metrics]

    # LEFT JOIN keeps payments that have no fee, so that they still count in other metrics.
    joins = []
    for join in ossie.relationships:
        pairs = zip(join.from_columns, join.to_columns, strict=True)
        condition = " AND ".join(f"{join.from_}.{a} = {join.to}.{b}" for a, b in pairs)
        joins.append(f"LEFT JOIN {join.to} ON {condition}")

    return "\n".join(
        [
            f"CREATE OR REPLACE VIEW {target.view} AS",
            "WITH " + ",\n".join(blocks),
            "SELECT\n    " + ",\n    ".join(columns),
            f"FROM {target.base}",
            *joins,
        ]
    )
