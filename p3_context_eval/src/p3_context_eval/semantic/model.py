"""Builds the semantic model from the knowledge cards and the shared tables file. No LLM.

The model is portable: it holds what the metrics mean and how they are calculated from the
source tables, and nothing about the view or any other object one platform builds from it.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from p3_context_eval.semantic.schemas import (
    AIContext,
    Dataset,
    Dimension,
    Expression,
    Extension,
    KnowledgeCard,
    Metric,
    OssieField,
    OssieModel,
    Relationship,
    SemanticModel,
    TablesFile,
    aggregate,
)
from shared.config import load_typed_config

COLUMN_REFERENCE = re.compile(r"\b([a-z_]\w*)\.([a-z_]\w*)\b")
METRIC_REFERENCE = re.compile(r"\bmetrics\.([a-z_]\w*)\b")


def load_tables(path: Path) -> TablesFile:
    return load_typed_config(TablesFile, path)


def load_cards(cards_dir: Path) -> list[KnowledgeCard]:
    """Every card in the folder, in file name order. The file name is the metric name."""
    cards = []
    for path in sorted(cards_dir.glob("*.yaml")):
        card = load_typed_config(KnowledgeCard, path)
        if card.name != path.stem:
            raise ValueError(f"{path.name} describes the metric {card.name}")
        cards.append(card)
    if not cards:
        raise ValueError(f"No knowledge cards in {cards_dir}")
    return cards


def load_model(path: Path) -> SemanticModel:
    """Read the generated file."""
    return load_typed_config(SemanticModel, path)


def build_model(cards: list[KnowledgeCard], tables: TablesFile) -> SemanticModel:
    """Combine cards and tables into one Ossie document."""
    cards = _expand_metric_references(cards)
    for card in cards:
        _check_value(card, tables)
        _check_verified_query(card, tables)
    return SemanticModel(
        semantic_model=[
            OssieModel(
                name=tables.name,
                description=tables.description,
                datasets=[
                    Dataset(
                        name=table.name,
                        source=table.source,
                        primary_key=table.key,
                        description=table.description,
                        fields=[
                            OssieField(
                                name=column.name,
                                expression=Expression.of(column.sql or column.name),
                                dimension=Dimension(is_time=column.is_time)
                                if column.dimension
                                else None,
                                description=column.description,
                            )
                            for column in table.columns
                        ],
                    )
                    for table in tables.tables
                ],
                relationships=[
                    Relationship(
                        name=f"{join.from_}_to_{join.to}",
                        from_=join.from_,
                        to=join.to,
                        from_columns=join.from_columns,
                        to_columns=join.to_columns,
                    )
                    for join in tables.joins
                ],
                metrics=[_metric(card) for card in cards],
            )
        ]
    )


def _expand_metric_references(cards: list[KnowledgeCard]) -> list[KnowledgeCard]:
    """Replace each ``metrics.name`` in a value with the value on that metric's card.

    Revenue can then be written as fees plus FX margin, and a change to the fees card reaches it.
    """
    by_name = {card.name: card for card in cards}

    def expand(card: KnowledgeCard) -> KnowledgeCard:
        def other_value(match: re.Match[str]) -> str:
            other = by_name.get(match[1])
            if other is None:
                raise ValueError(f"{card.name}: there is no card for {match[0]}")
            if METRIC_REFERENCE.search(other.computation.value):
                raise ValueError(f"{card.name}: {match[0]} is itself built from other metrics")
            if (other.unit, other.computation.aggregation) != (
                card.unit,
                card.computation.aggregation,
            ):
                raise ValueError(f"{card.name}: {match[0]} has a different unit or aggregation")
            return f"({other.computation.value})"

        value = METRIC_REFERENCE.sub(other_value, card.computation.value)
        computation = card.computation.model_copy(update={"value": value})
        return card.model_copy(update={"computation": computation})

    return [expand(card) for card in cards]


def _instructions(card: KnowledgeCard) -> str | None:
    """The card's warnings as plain sentences for the LLM."""
    parts = (
        ("Does not include", card.meaning.excludes),
        ("Not the same as", card.meaning.not_to_be_confused_with),
        ("Ask a clarifying question if", card.usage.clarify_if),
    )
    return " ".join(f"{label}: {'; '.join(items)}." for label, items in parts if items) or None


def _metric(card: KnowledgeCard) -> Metric:
    computation = card.computation
    return Metric(
        name=card.name,
        expression=Expression.of(aggregate(computation.aggregation, computation.value)),
        description=card.meaning.definition,
        ai_context=AIContext(
            instructions=_instructions(card),
            synonyms=card.meaning.synonyms,
            examples=card.usage.example_questions,
            verified_query=computation.verified_query,
        ),
        custom_extensions=[
            Extension.of(
                owner=card.governance.owner,
                approved_by=card.governance.approved_by,
                status=card.status,
                domain=card.domain,
                version=card.version,
                unit=card.unit,
                aggregation=computation.aggregation,
            )
        ],
    )


def _check_value(card: KnowledgeCard, tables: TablesFile) -> None:
    """The value must use table.column names that exist in the tables file."""
    columns = {t.name: {c.name for c in t.columns} for t in tables.tables}
    references = COLUMN_REFERENCE.findall(card.computation.value)
    if not references:
        raise ValueError(f"{card.name}: value must refer to at least one table.column")
    for table, column in references:
        if column not in columns.get(table, set()):
            raise ValueError(f"{card.name}: {table}.{column} is not in the tables file")


def _check_verified_query(card: KnowledgeCard, tables: TablesFile) -> None:
    """The verified query must read the source tables, so that any platform can run it.

    That it gives the right figure is tested against the golden query, not checked here.
    """
    sources = {t.source.lower() for t in tables.tables if " " not in t.source.strip()}
    query = card.computation.verified_query.lower()
    if not any(re.search(rf"\b{re.escape(source)}\b", query) for source in sources):
        raise ValueError(
            f"{card.name}: verified_query must read the source tables, such as {sorted(sources)[0]}"
        )


def to_yaml(model: SemanticModel) -> str:
    """The generated file, in a fixed order so that a change shows up as a small diff."""
    body = yaml.safe_dump(
        model.model_dump(by_alias=True, exclude_none=True),
        sort_keys=False,
        allow_unicode=True,
        width=100,
    )
    return f"# Generated by `uv run task p3-build`. Edit the cards or tables, not this.\n{body}"
