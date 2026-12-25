"""configs/column_classification.yaml classifies every SBA column exactly once, and the model
reads only columns classified as known at origination, none of them a location."""

from pathlib import Path

from p1_credit_ml.data.load import COLUMNS
from p1_credit_ml.features.build import RAW_COLUMNS
from shared.config import read_yaml

CLASSES = {"known_at_origination", "post_origination_outcome", "identifier", "unclear"}
FILE = Path(__file__).parents[2] / "configs" / "column_classification.yaml"


def test_every_column_is_classified_once_with_a_valid_class():
    columns = read_yaml(FILE)["columns"]
    names = [c["name"] for c in columns]

    assert sorted(names) == sorted(COLUMNS)  # every column, none twice
    unclassified = [c["name"] for c in columns if c["classification"] not in CLASSES]
    assert unclassified == []


def test_the_model_reads_only_fields_known_at_origination():
    classes = {c["name"]: c["classification"] for c in read_yaml(FILE)["columns"]}

    assert {name: classes[name] for name in RAW_COLUMNS} == dict.fromkeys(
        RAW_COLUMNS, "known_at_origination"
    )


def test_no_location_field_is_used():
    location = ("State", "City", "Zip", "County", "Street", "District", "Congressional")
    assert [n for n in RAW_COLUMNS if any(word in n for word in location)] == []
