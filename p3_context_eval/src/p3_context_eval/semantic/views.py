"""Turns the semantic model into the SQL that creates the semantic view."""

from __future__ import annotations

from p3_context_eval.semantic.schemas import Dataset, SemanticModel


def source_sql(dataset: Dataset) -> str:
    """What to put after FROM: a table name as it is, or a query in brackets."""
    source = dataset.source.strip()
    is_query = source.upper().startswith(("SELECT", "WITH"))
    return f"({source})" if is_query else source


def view_sql(model: SemanticModel) -> str:
    """One ``CREATE OR REPLACE VIEW`` statement with one row per row of the base dataset.

    The view has a column for every field with a ``dimension``, then one column per metric
    with the metric's value for that row (``metric.row_value AS metric.view_column``).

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
    ossie = model.model

    blocks = []
    for dataset in ossie.datasets:
        fields = ",\n        ".join(f"{f.expression.sql} AS {f.name}" for f in dataset.fields)
        blocks.append(
            f"{dataset.name} AS (\n    SELECT\n        {fields}\n    FROM {source_sql(dataset)}\n)"
        )

    columns = [f"{d.name}.{f.name}" for d in ossie.datasets for f in d.fields if f.dimension]
    columns += [f"{metric.row_value} AS {metric.view_column}" for metric in ossie.metrics]

    # LEFT JOIN keeps payments that have no fee, so that they still count in other metrics.
    joins = []
    for join in ossie.relationships:
        pairs = zip(join.from_columns, join.to_columns, strict=True)
        condition = " AND ".join(f"{join.from_}.{a} = {join.to}.{b}" for a, b in pairs)
        joins.append(f"LEFT JOIN {join.to} ON {condition}")

    return "\n".join(
        [
            f"CREATE OR REPLACE VIEW {ossie.view} AS",
            "WITH " + ",\n".join(blocks),
            "SELECT\n    " + ",\n    ".join(columns),
            f"FROM {ossie.base}",
            *joins,
        ]
    )
