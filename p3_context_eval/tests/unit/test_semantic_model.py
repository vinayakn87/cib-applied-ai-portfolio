"""Rules for the files in the semantic layer, and for the model generated from them."""

import copy
import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from pydantic import ValidationError

from p3_context_eval.semantic.model import build_model, to_yaml
from p3_context_eval.semantic.schemas import KnowledgeCard, TablesFile

OSSIE_SCHEMA = Path(__file__).parents[1] / "fixtures" / "ossie-0.1.1.schema.json"

CARD = {
    "name": "fees",
    "domain": "Payments",
    "version": 1,
    "status": "draft",
    "unit": "USD",
    "meaning": {
        "definition": "Test definition",
        "excludes": ["FX margin"],
        "synonyms": ["charges"],
        "not_to_be_confused_with": ["revenue"],
    },
    "usage": {
        "example_questions": ["What were our fees?"],
        "clarify_if": ["no period is given"],
    },
    "computation": {
        "value": "fees.amount * rates.usd",
        "aggregation": "SUM",
        "verified_query": "SELECT SUM(amount) FROM main.fees",
    },
    "governance": {"owner": "Test owner"},
}
TABLES = {
    "name": "test_bank",
    "description": "Test",
    "tables": [
        {
            "name": "payments",
            "source": "main.payments",
            "key": ["id"],
            "description": "Payments",
            "columns": [{"name": "id", "dimension": True}, {"name": "day", "dimension": True}],
        },
        {
            "name": "fees",
            "source": "main.fees",
            "key": ["id"],
            "description": "Fees",
            "columns": [{"name": "id"}, {"name": "amount"}, {"name": "currency"}],
        },
        {
            "name": "rates",
            "source": "SELECT currency, usd FROM main.rates",
            "key": ["currency"],
            "description": "Rates",
            "columns": [{"name": "currency"}, {"name": "usd"}],
        },
    ],
    "joins": [
        {"from": "payments", "to": "fees", "from_columns": ["id"], "to_columns": ["id"]},
        {"from": "fees", "to": "rates", "from_columns": ["currency"], "to_columns": ["currency"]},
    ],
}


def card_with(group, **changes):
    """The test card with some keys of one group changed, or removed when the value is None."""
    values = {k: v for k, v in (CARD[group] | changes).items() if v is not None}
    return {**CARD, group: values}


@pytest.fixture
def model():
    return build_model([KnowledgeCard(**CARD)], TablesFile(**TABLES))


def test_generated_model_is_valid_ossie(model):
    schema = json.loads(OSSIE_SCHEMA.read_text(encoding="utf-8"))

    jsonschema.validate(yaml.safe_load(to_yaml(model)), schema)


def test_model_names_no_view(model):
    """The model is portable: what a platform builds from it is not written into it."""
    text = to_yaml(model)

    assert "view" not in text.lower()
    assert [f.name for f in model.model.datasets[0].fields if f.dimension] == ["id", "day"]


def test_card_content_reaches_the_model(model):
    metric = model.model.metrics[0]

    assert metric.description == "Test definition"
    assert metric.ai_context.synonyms == ["charges"]
    assert metric.ai_context.instructions == (
        "Does not include: FX margin. Not the same as: revenue. "
        "Ask a clarifying question if: no period is given."
    )
    assert metric.ai_context.verified_query == "SELECT SUM(amount) FROM main.fees"
    assert metric.expression.sql == "SUM(fees.amount * rates.usd)"
    assert metric.row_value == "fees.amount * rates.usd"
    assert metric.attributes["owner"] == "Test owner"
    assert metric.attributes["unit"] == "USD"
    assert metric.attributes["aggregation"] == "SUM"
    assert metric.attributes["version"] == 1
    assert metric.attributes["status"] == "draft"


@pytest.mark.parametrize(
    ("group", "field"),
    [
        ("meaning", "definition"),
        ("computation", "value"),
        ("computation", "verified_query"),
        ("governance", "owner"),
    ],
)
def test_card_needs_every_governed_field(group, field):
    with pytest.raises(ValidationError, match=f"{group}.{field}"):
        KnowledgeCard(**card_with(group, **{field: None}))


def test_certified_card_needs_an_approver():
    with pytest.raises(ValidationError, match="no approved_by"):
        KnowledgeCard(**{**CARD, "status": "certified"})

    approved = card_with("governance", approved_by="Payments owner")
    assert KnowledgeCard(**{**approved, "status": "certified"}).status == "certified"


def test_count_distinct_reaches_the_model():
    card = card_with(
        "computation",
        value="CASE WHEN fees.amount > 0 THEN fees.id END",
        aggregation="COUNT_DISTINCT",
        verified_query="select count(distinct id) from main.fees where amount > 0",
    )
    model = build_model(
        [KnowledgeCard(**{**card, "name": "fee_count", "unit": None})], TablesFile(**TABLES)
    )
    metric = model.model.metrics[0]

    assert metric.expression.sql == "COUNT(DISTINCT CASE WHEN fees.amount > 0 THEN fees.id END)"
    assert metric.row_value == "CASE WHEN fees.amount > 0 THEN fees.id END"


def test_amount_needs_a_unit():
    with pytest.raises(ValidationError, match="fees needs a unit"):
        KnowledgeCard(**{**CARD, "unit": None})


def test_card_rejects_unknown_key():
    with pytest.raises(ValidationError, match="synonym"):
        KnowledgeCard(**card_with("meaning", synonym=["typo"]))


def test_unfinished_card_is_rejected():
    with pytest.raises(ValidationError, match="fees still contains TODO"):
        KnowledgeCard(**card_with("meaning", synonyms=["TODO"]))


@pytest.mark.parametrize("value", ["fees.missing", "missing.amount"])
def test_value_must_use_known_columns(value):
    card = KnowledgeCard(**card_with("computation", value=value))

    with pytest.raises(ValueError, match=f"{value} is not in the tables file"):
        build_model([card], TablesFile(**TABLES))


def metric_card(name, value, **changes):
    card = card_with("computation", value=value)
    return KnowledgeCard(**{**card, "name": name, **changes})


def test_metric_can_be_built_from_another_card():
    revenue_card = metric_card("revenue", "COALESCE(metrics.fees, 0) + fees.amount")

    model = build_model([KnowledgeCard(**CARD), revenue_card], TablesFile(**TABLES))
    revenue = model.model.metrics[1]

    assert revenue.row_value == "COALESCE((fees.amount * rates.usd), 0) + fees.amount"


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("metrics.missing", "no card for metrics.missing"),
        ("metrics.total", "metrics.total is itself built from other metrics"),
        ("metrics.fees_in_euro", "metrics.fees_in_euro has a different unit"),
    ],
)
def test_metric_reference_must_be_usable(value, message):
    in_euro = metric_card("fees_in_euro", "fees.amount", unit="EUR")
    cards = [KnowledgeCard(**CARD), metric_card("total", "metrics.fees"), in_euro]

    with pytest.raises(ValueError, match=message):
        build_model([*cards, metric_card("revenue", value)], TablesFile(**TABLES))


@pytest.mark.parametrize(
    "query",
    [
        "SELECT SUM(fees_usd) FROM payments_view",  # a view, which only one platform has
        "SELECT SUM(amount) FROM main.fees_archive",  # a name that only starts like a source
    ],
)
def test_verified_query_must_read_the_source_tables(query):
    card = KnowledgeCard(**card_with("computation", verified_query=query))

    with pytest.raises(ValueError, match="verified_query must read the source tables"):
        build_model([card], TablesFile(**TABLES))


def test_join_must_end_on_the_key():
    tables = copy.deepcopy(TABLES)
    tables["tables"][1]["key"] = ["id", "currency"]  # several fees per payment

    with pytest.raises(ValidationError, match="rows can multiply"):
        TablesFile(**tables)


def test_joins_must_start_from_a_defined_table():
    tables = copy.deepcopy(TABLES)
    tables["joins"][0]["from"] = "transfers"

    with pytest.raises(ValidationError, match="the joins start from transfers"):
        TablesFile(**tables)


def test_join_must_start_from_a_joined_table():
    tables = copy.deepcopy(TABLES)
    tables["joins"].reverse()

    with pytest.raises(ValidationError, match="payments is not joined yet"):
        TablesFile(**tables)
