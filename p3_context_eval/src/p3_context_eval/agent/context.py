"""Turns what the LLM may know into the text it reads: one context per version being compared.

- v1: a data dictionary of the original tables: their columns and types, plus everything in the
  shared tables file (what each column means, keys, calculated columns, the USD rates query and
  the joins). No metric definitions.
- v2: v1 plus the metric definitions as text, generated from the same semantic model as v3, with
  one verified query per metric on the original tables.
- v3: the semantic view. The original tables, joins and formulas are left out: the view already
  covers them, and the LLM should not be tempted to rebuild them.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

import duckdb

from p3_context_eval.semantic.schemas import Dataset, Metric, SemanticModel, Strict, aggregate

BANK = "bank.main"
BANK_TABLES = ("payments", "accounts", "clients", "fees", "fx_rates")  # what the metrics use


class Version(StrEnum):
    V1 = "v1"
    V2 = "v2"
    V3 = "v3"

    @property
    def label(self) -> str:
        """The name used in reports and result folders."""
        return {
            Version.V1: "v1_data_dictionary",
            Version.V2: "v2_definitions_as_text",
            Version.V3: "v3_semantic_view",
        }[self]


class AgentContext(Strict):
    version: Version
    text: str


def allowed_tables(version: Version, model: SemanticModel) -> set[str]:
    """The tables the LLM's SQL may read, lower case and fully qualified."""
    if version is Version.V3:
        return {model.model.view.lower()}
    return {f"{BANK}.{table}" for table in BANK_TABLES}


def build_context(
    version: Version,
    model: SemanticModel,
    connection: duckdb.DuckDBPyConnection,
    verified: Mapping[str, str] | None = None,
) -> AgentContext:
    """The context for one version. v2 needs one verified query per metric, on the bank tables."""
    match version:
        case Version.V1:
            text = dictionary_context(model, connection, DICTIONARY_INTRO[Version.V1])
        case Version.V2:
            if verified is None or (
                missing := {m.name for m in model.model.metrics} - set(verified)
            ):
                raise ValueError(f"v2 needs a verified query for every metric, missing: {missing}")
            text = text_context(model, connection, verified)
        case Version.V3:
            text = semantic_context(model)
    return AgentContext(version=version, text=text)


# --- v1 -------------------------------------------------------------------------

# The one sentence that differs between v1 and v2's dictionary: v2 goes on to give metric formulas.
DICTIONARY_INTRO = {
    Version.V1: "Each name below is a table or a query on the tables above, with what its "
    "columns mean. None of them can be read directly: write the joins and queries yourself.",
    Version.V2: "The metric formulas below use these names. Each one is a table or a query on the "
    "tables above, not something you can read directly.",
}


def dictionary_context(
    model: SemanticModel, connection: duckdb.DuckDBPyConnection, intro: str
) -> str:
    """The data dictionary: the tables, then what is in the shared tables file, then the joins."""
    ossie = model.model
    return "\n\n".join(
        [
            f"# Data: {ossie.name}\n\n{ossie.description}",
            table_context(connection),
            "## How the tables are used",
            intro,
            *(_dataset_text(dataset) for dataset in ossie.datasets),
            "## Joins",
            "\n".join(
                "- "
                + " AND ".join(
                    f"{r.from_}.{a} = {r.to}.{b}"
                    for a, b in zip(r.from_columns, r.to_columns, strict=True)
                )
                for r in ossie.relationships
            ),
        ]
    )


def _dataset_text(dataset: Dataset) -> str:
    source = dataset.source.strip()
    where = f"the query\n\n```sql\n{source}\n```" if " " in source else f"`{source}`"
    lines = [
        f"### {dataset.name}",
        f"{dataset.description} Key: {', '.join(dataset.primary_key)}. From {where}",
    ]
    for field in dataset.fields:
        sql = field.expression.sql
        calculated = f" = {sql}" if sql != field.name else ""
        about = f": {field.description}" if field.description else ""
        lines.append(f"- {field.name}{calculated}{about}")
    return "\n".join(lines)


def table_context(connection: duckdb.DuckDBPyConnection) -> str:
    """Each original table with its column names and types, read from DuckDB."""
    catalog, schema = BANK.split(".")
    rows = connection.execute(
        """
        SELECT table_name, column_name, data_type FROM information_schema.columns
        WHERE table_catalog = ? AND table_schema = ? AND list_contains(?, table_name)
        ORDER BY table_name, ordinal_position
        """,
        [catalog, schema, list(BANK_TABLES)],
    ).fetchall()
    tables: dict[str, list[str]] = {}
    for table, column, data_type in rows:
        tables.setdefault(table, []).append(f"{column} {data_type}")
    if missing := set(BANK_TABLES) - set(tables):
        raise ValueError(f"the bank has no table {', '.join(sorted(missing))}")
    names = ", ".join(f"`{BANK}.{table}`" for table in BANK_TABLES)
    return "\n\n".join(
        [
            f"SQL must be DuckDB SQL that reads only these tables, by their full names: {names}.",
            "## Tables",
            *(
                f"### {BANK}.{table}\n\n" + "\n".join(f"- {c}" for c in tables[table])
                for table in BANK_TABLES
            ),
        ]
    )


# --- v2 -------------------------------------------------------------------------


def text_context(
    model: SemanticModel, connection: duckdb.DuckDBPyConnection, verified: Mapping[str, str]
) -> str:
    """v1's data dictionary plus the metric definitions and their verified queries."""
    ossie = model.model
    return "\n\n".join(
        [
            dictionary_context(model, connection, DICTIONARY_INTRO[Version.V2]),
            "## Metrics",
            *(_metric_text_on_tables(metric, verified[metric.name]) for metric in ossie.metrics),
        ]
    )


def _metric_text_on_tables(metric: Metric, verified_query: str) -> str:
    context = metric.ai_context
    lines = [
        f"### {metric.name}",
        f"- Definition: {metric.description}",
        f"- Formula: {metric.expression.sql}",
        f"- Unit: {metric.attributes['unit'] or 'a count'}",
    ]
    if context.instructions:
        lines.append(f"- Notes: {context.instructions}")
    if context.synonyms:
        lines.append(f"- Also called: {', '.join(context.synonyms)}")
    lines.append(f"- Example questions: {' '.join(context.examples)}")
    lines.append(f"- Verified query:\n\n```sql\n{verified_query.strip()}\n```")
    return "\n".join(lines)


# --- v3 -------------------------------------------------------------------------


def semantic_context(model: SemanticModel) -> str:
    """The metrics and the view's columns, as Markdown."""
    ossie = model.model
    base = next(d for d in ossie.datasets if d.name == ossie.base)
    columns = [
        f"- {field.name}: {field.description or field.name}"
        for dataset in ossie.datasets
        for field in dataset.fields
        if field.dimension
    ]
    return "\n\n".join(
        [
            f"# Data: {ossie.name}\n\n{ossie.description}",
            f"SQL must be DuckDB SQL that reads only `{ossie.view}`. {base.description}",
            "## Metrics",
            *(_metric_text(metric) for metric in ossie.metrics),
            "## Columns for filters and breakdowns",
            "\n".join(columns),
        ]
    )


def _metric_text(metric: Metric) -> str:
    context = metric.ai_context
    formula = aggregate(metric.attributes["aggregation"], metric.view_column)
    lines = [
        f"### {metric.name}",
        f"- Definition: {metric.description}",
        f"- Formula: {formula}",
        f"- Unit: {metric.attributes['unit'] or 'a count'}",
    ]
    if context.instructions:
        lines.append(f"- Notes: {context.instructions}")
    if context.synonyms:
        lines.append(f"- Also called: {', '.join(context.synonyms)}")
    lines.append(f"- Example questions: {' '.join(context.examples)}")
    lines.append(f"- Verified query:\n\n```sql\n{context.verified_query}\n```")
    return "\n".join(lines)
