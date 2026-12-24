"""Shapes of the files in the semantic layer.

Two are written by people: ``KnowledgeCard`` (one per metric) and ``TablesFile``. One is
generated from them: ``SemanticModel``, in the Apache Ossie 0.1.1 format. It is portable: it
names no view or other object of one platform.

``ViewTarget`` is written by people too, but belongs to one target, the DuckDB view used in this
demo. It is kept out of the semantic model.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

OSSIE_VERSION = "0.1.1"
IDENTIFIER = r"^[a-z][a-z0-9_]*$"


class Strict(BaseModel):
    """Unknown keys are errors, so a typo in a YAML file cannot be ignored silently."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


# --- files written by people --------------------------------------------------


def _strings(value: Any) -> Iterator[str]:
    match value:
        case str():
            yield value
        case dict():
            for item in value.values():
                yield from _strings(item)
        case list():
            for item in value:
                yield from _strings(item)


class Authored(Strict):
    @model_validator(mode="before")
    @classmethod
    def _is_filled_in(cls, data: Any) -> Any:
        if any(text.strip() == "TODO" for text in _strings(data)):
            name = data.get("name", "file") if isinstance(data, dict) else "file"
            raise ValueError(f"{name} still contains TODO")
        return data


class Meaning(Strict):
    definition: str = Field(min_length=1)
    excludes: list[str] = []
    synonyms: list[str] = []
    not_to_be_confused_with: list[str] = []


class Usage(Strict):
    example_questions: list[str] = Field(min_length=1)
    clarify_if: list[str] = []


def aggregate(aggregation: str, sql: str) -> str:
    """The aggregation applied to a column or formula, for example ``SUM(fees_usd)``."""
    if aggregation == "COUNT_DISTINCT":
        return f"COUNT(DISTINCT {sql})"
    return f"{aggregation}({sql})"


class Computation(Strict):
    # The amount for one payment, from table.column names or from other cards (metrics.name).
    value: str = Field(min_length=1)
    aggregation: Literal["SUM", "COUNT", "COUNT_DISTINCT", "AVG"]
    verified_query: str = Field(min_length=1)  # simplest query for the metric, on source tables


class Governance(Strict):
    owner: str = Field(min_length=1)
    approved_by: str | None = None


class KnowledgeCard(Authored):
    """Everything about one metric: what it means, who owns it and how it is calculated."""

    name: str = Field(pattern=IDENTIFIER)
    domain: str = Field(min_length=1)
    version: int = Field(ge=1)
    status: Literal["draft", "certified"]
    unit: str | None = Field(default=None, pattern=r"^[A-Za-z]+$")  # left out for a count
    meaning: Meaning
    usage: Usage
    computation: Computation
    governance: Governance

    @model_validator(mode="after")
    def _certified_needs_an_approver(self) -> Self:
        if self.status == "certified" and not self.governance.approved_by:
            raise ValueError(f"{self.name} is certified but has no approved_by")
        return self

    @model_validator(mode="after")
    def _only_a_count_has_no_unit(self) -> Self:
        if self.unit is None and not self.computation.aggregation.startswith("COUNT"):
            raise ValueError(f"{self.name} needs a unit, because it is not a count")
        return self


class Column(Strict):
    name: str = Field(pattern=IDENTIFIER)
    sql: str | None = None  # defaults to the column's own name
    dimension: bool = False  # available for filters and breakdowns
    is_time: bool = False
    description: str | None = None


class Table(Authored):
    name: str = Field(pattern=IDENTIFIER)
    source: str = Field(min_length=1)  # database.schema.table, or a query
    key: list[str] = Field(min_length=1)
    description: str
    columns: list[Column] = Field(min_length=1)


class Join(Strict):
    from_: str = Field(alias="from")
    to: str
    from_columns: list[str] = Field(min_length=1)
    to_columns: list[str] = Field(min_length=1)


class TablesFile(Strict):
    """The tables, joins and breakdowns that every metric uses."""

    name: str = Field(pattern=IDENTIFIER)
    description: str
    tables: list[Table] = Field(min_length=1)
    joins: list[Join]

    @property
    def root(self) -> str:
        """The table the joins start from: the first join's ``from``, or the only table."""
        return self.joins[0].from_ if self.joins else self.tables[0].name

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        columns = {t.name: {c.name for c in t.columns} for t in self.tables}
        keys = {t.name: set(t.key) for t in self.tables}
        if len(columns) != len(self.tables):
            raise ValueError("table names must be unique")
        if self.root not in columns:
            raise ValueError(f"the joins start from {self.root}, which is not defined")
        for table, key in keys.items():
            if unknown := key - columns[table]:
                raise ValueError(f"key of {table} uses unknown columns {sorted(unknown)}")

        joined = {self.root}
        for join in self.joins:
            label = f"join {join.from_} -> {join.to}"
            if join.from_ not in joined:
                raise ValueError(f"{label}: {join.from_} is not joined yet")
            if join.to not in columns or join.to in joined:
                raise ValueError(f"{label}: {join.to} is unknown or already joined")
            if len(join.from_columns) != len(join.to_columns):
                raise ValueError(f"{label}: both sides need the same number of columns")
            if unknown := set(join.from_columns) - columns[join.from_]:
                raise ValueError(f"{label}: unknown columns {sorted(unknown)}")
            if set(join.to_columns) != keys[join.to]:
                raise ValueError(f"{label}: must end on the key of {join.to}, or rows can multiply")
            joined.add(join.to)
        if unused := set(columns) - joined:
            raise ValueError(f"tables never joined: {sorted(unused)}")
        return self


class ViewTarget(Authored):
    """The DuckDB view built from the semantic model: one target of it, not part of it."""

    view: str = Field(pattern=IDENTIFIER)
    base: str  # dataset with one row per row of the view
    verified_queries: dict[str, str]  # metric name: the simplest query for it, on the view


# --- generated file: Apache Ossie 0.1.1 ---------------------------------------


class DialectExpression(Strict):
    dialect: Literal["ANSI_SQL"] = "ANSI_SQL"
    expression: str


class Expression(Strict):
    dialects: list[DialectExpression] = Field(min_length=1)

    @classmethod
    def of(cls, sql: str) -> Self:
        return cls(dialects=[DialectExpression(expression=sql)])

    @property
    def sql(self) -> str:
        return self.dialects[0].expression


class Extension(Strict):
    """Attributes that Ossie 0.1.1 has no field for. The format stores them as a JSON string."""

    vendor_name: Literal["COMMON"] = "COMMON"
    data: str

    @classmethod
    def of(cls, **values: Any) -> Self:
        return cls(data=json.dumps(values))


class AIContext(Strict):
    """Ossie allows extra keys here, which is where the verified query goes."""

    instructions: str | None = None
    synonyms: list[str]
    examples: list[str]
    verified_query: str


class Dimension(Strict):
    is_time: bool


class OssieField(Strict):
    name: str
    expression: Expression
    dimension: Dimension | None = None  # set only for fields to filter and group by
    description: str | None = None


class Dataset(Strict):
    name: str
    source: str
    primary_key: list[str]
    description: str
    fields: list[OssieField]


class Relationship(Strict):
    name: str
    from_: str = Field(alias="from")
    to: str
    from_columns: list[str]
    to_columns: list[str]


class Metric(Strict):
    name: str
    expression: Expression
    description: str
    ai_context: AIContext
    custom_extensions: list[Extension]

    @property
    def attributes(self) -> dict[str, Any]:
        """Governance details, such as owner, version, status, unit and aggregation."""
        return json.loads(self.custom_extensions[0].data)

    @property
    def row_value(self) -> str:
        """The amount for one payment: the formula without its aggregation."""
        opening = aggregate(self.attributes["aggregation"], "").removesuffix(")")
        return self.expression.sql.removeprefix(opening).removesuffix(")")


class OssieModel(Strict):
    name: str
    description: str
    datasets: list[Dataset]
    relationships: list[Relationship]
    metrics: list[Metric]


class SemanticModel(Strict):
    """A whole Ossie 0.1.1 document with one model in it."""

    version: Literal["0.1.1"] = OSSIE_VERSION
    semantic_model: list[OssieModel] = Field(min_length=1, max_length=1)

    @property
    def model(self) -> OssieModel:
        return self.semantic_model[0]
