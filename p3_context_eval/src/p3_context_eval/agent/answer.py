"""Runs a checked query and shows the result. All figures come from DuckDB."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import duckdb

from p3_context_eval.agent.schemas import (
    Answer,
    Cell,
    ClarifyingQuestion,
    CouldNotAnswer,
    CouldNotAnswerError,
    MetricUsed,
    Query,
    Refusal,
    Result,
)
from p3_context_eval.semantic.schemas import SemanticModel
from p3_context_eval.semantic.views import source_sql

MAX_ROWS_SHOWN = 50


def run_query(query: Query, model: SemanticModel, connection: duckdb.DuckDBPyConnection) -> Answer:
    """Run SQL that has passed ``check_query`` and add the definitions and the data date."""
    try:
        cursor = connection.execute(query.sql)
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
    except duckdb.Error as error:
        raise CouldNotAnswerError(f"The SQL failed: {str(error).splitlines()[0]}") from error
    # A filter on a value that does not exist, such as a misspelt sector, gives an empty total.
    if all(value is None for row in rows for value in row):
        raise CouldNotAnswerError("No payments match the filters in the SQL")

    return Answer(
        title=query.title,
        columns=columns,
        rows=rows,
        metrics=_metrics_used(query, model),
        sql=query.sql,
        data_to=_data_to(model, connection),
    )


def _metrics_used(query: Query, model: SemanticModel) -> list[MetricUsed]:
    return [
        MetricUsed(
            name=metric.name,
            definition=metric.description,
            **{key: metric.attributes[key] for key in ("version", "status", "owner", "unit")},
        )
        for metric in model.model.metrics
        if metric.name in query.metrics
    ]


def _data_to(model: SemanticModel, connection: duckdb.DuckDBPyConnection) -> date:
    """The latest date in the data: the model's first time field (the booking date), read from
    its source table, so that no version needs the view for it."""
    dataset, field = next(
        (dataset, field)
        for dataset in model.model.datasets
        for field in dataset.fields
        if field.dimension and field.dimension.is_time
    )
    sql = f"SELECT max({field.expression.sql}) FROM {source_sql(dataset)}"
    (latest,) = connection.execute(sql).fetchone()
    return latest


def to_text(result: Result) -> str:
    """The result as the user sees it in the terminal."""
    match result.outcome:
        case ClarifyingQuestion(question=question):
            return f"Please clarify: {question}"
        case Refusal(reason=reason):
            return f"This can't be answered from the data: {reason}"
        case CouldNotAnswer(reason=reason, sql=sql):
            return f"Could not answer: {reason}" + (f"\n\nSQL:\n{sql}" if sql else "")
        case Answer() as answer:
            return _answer_text(answer)


def _answer_text(answer: Answer) -> str:
    table = [answer.columns, *([_cell(v) for v in row] for row in answer.rows[:MAX_ROWS_SHOWN])]
    widths = [max(len(row[i]) for row in table) for i in range(len(answer.columns))]
    lines = [
        "  ".join(v.ljust(w) for v, w in zip(row, widths, strict=True)).rstrip() for row in table
    ]
    lines.insert(1, "  ".join("-" * width for width in widths))
    if (hidden := len(answer.rows) - MAX_ROWS_SHOWN) > 0:
        lines.append(f"... and {hidden:,} more rows")

    definitions = [
        f"{m.name} v{m.version} ({m.status}, owner {m.owner}, {m.unit or 'count'}): {m.definition}"
        for m in answer.metrics
    ]
    return "\n\n".join(
        [
            answer.title,
            "\n".join(lines),
            "Definitions:\n" + "\n".join(definitions),
            f"SQL:\n{answer.sql.strip()}",
            f"Data runs to {answer.data_to}.",
        ]
    )


def _cell(value: Cell) -> str:
    if value is None:
        return "-"
    if isinstance(value, float | Decimal):
        return f"{value:,.2f}"
    if isinstance(value, int) and abs(value) >= 10_000:  # leaves a year such as 2026 alone
        return f"{value:,}"
    return str(value)
