"""configs/column_classification.yaml classifies every SBA column exactly once.

Fails until Vinayak fills in the classification for every column.
"""

from pathlib import Path

from p1_credit_ml.data.load import COLUMNS
from shared.config import read_yaml

CLASSES = {"known_at_origination", "post_origination_outcome", "identifier", "unclear"}
FILE = Path(__file__).parents[2] / "configs" / "column_classification.yaml"


def test_every_column_is_classified_once_with_a_valid_class():
    columns = read_yaml(FILE)["columns"]
    names = [c["name"] for c in columns]

    assert sorted(names) == sorted(COLUMNS)  # every column, none twice
    unclassified = [c["name"] for c in columns if c["classification"] not in CLASSES]
    assert unclassified == []
