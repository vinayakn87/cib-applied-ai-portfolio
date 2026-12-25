"""configs/base.yaml is valid, and the rules that protect the split hold."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from p1_credit_ml.config import P1Config
from shared.config import load_typed_config, read_yaml

BASE = Path(__file__).parents[2] / "configs" / "base.yaml"


def with_changes(section: str, **values: object) -> dict:
    raw = read_yaml(BASE)
    raw[section] = raw[section] | values
    return raw


def test_base_config_loads():
    config = load_typed_config(P1Config, BASE)

    assert config.split.train.last < config.split.test.first
    assert "test FY2023" in config.summary()


@pytest.mark.parametrize(
    "split",
    [
        {"validation": {"first": 2015, "last": 2016}},  # overlaps training
        {"test": {"first": 2016, "last": 2018}},  # overlaps validation
        {"train": {"first": 2016, "last": 2010}},  # backwards
    ],
)
def test_split_must_be_out_of_time(split):
    with pytest.raises(ValidationError):
        P1Config.model_validate(with_changes("split", **split))


def test_target_window_must_be_positive():
    with pytest.raises(ValidationError):
        P1Config.model_validate(with_changes("target", window_months=0))
