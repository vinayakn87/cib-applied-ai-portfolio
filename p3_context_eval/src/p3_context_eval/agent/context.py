"""Turns the semantic model into the text the LLM reads.

The raw tables, joins and formulas are left out: the view already covers them, and the LLM
should not be tempted to rebuild them.
"""

from __future__ import annotations

from p3_context_eval.semantic.schemas import Metric, SemanticModel, aggregate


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
