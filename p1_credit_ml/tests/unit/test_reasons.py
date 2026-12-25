"""Reason text and the choice of the three features that moved the score most."""

import numpy as np
import pandas as pd
import pytest

from p1_credit_ml.features.build import OTHER
from p1_credit_ml.models.reasons import describe, numeric_bin, reason_codes

SPLITS = [12_650.0, 25_350.0, 150_850.0]


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (5_000, "under $12,650"),
        (12_650, "$12,650 to under $25,350"),
        (100_000, "$25,350 to under $150,850"),
        (150_850, "$150,850 or more"),
        (np.nan, "not given"),
        (None, "not given"),
    ],
)
def test_numeric_bin(value, text):
    assert numeric_bin(value, SPLITS, lambda x: f"${x:,.0f}") == text


def test_describe_each_kind_of_feature():
    assert describe("loan_amount", 5_000, SPLITS) == "Loan amount under $12,650"
    assert (
        describe("guarantee_share", 0.75, [0.5, 0.85])
        == "SBA guarantee 50% to under 85% of the loan"
    )
    assert describe("jobs_supported", 2, [0.5, 3.5]) == "Jobs supported 1 to under 4"
    assert describe("has_collateral", 0, []) == "No collateral"
    assert describe("is_revolver", 1, []) == "Revolving line of credit"
    assert describe("naics_sector", "72", []) == (
        "Industry: accommodation and food services (NAICS 72)"
    )
    assert describe("naics_sector", OTHER, []) == "Industry: other or not given"
    assert describe("business_age", "startup", []) == "Startup: the loan opens the business"
    assert describe("business_type", "CORPORATION", []) == "Business type: corporation"


def test_reason_codes_pick_the_largest_gaps_with_their_direction():
    features = pd.Series(
        {"loan_amount": 5_000, "has_collateral": 1, "business_age": "startup", "is_revolver": 0}
    )
    points = pd.Series(
        {"loan_amount": 40.0, "has_collateral": 70.0, "business_age": 55.0, "is_revolver": 61.0}
    )
    reference = {
        "loan_amount": 60.0,
        "has_collateral": 60.0,
        "business_age": 60.0,
        "is_revolver": 60.0,
    }

    reasons = reason_codes(features, points, reference, {"loan_amount": SPLITS})

    assert [r["feature"] for r in reasons] == ["loan_amount", "has_collateral", "business_age"]
    assert reasons[0] == {
        "feature": "loan_amount",
        "text": "↑ Loan amount under $12,650 raises the PD",
        "direction": "raises",
        "points_vs_average": -20.0,
    }
    assert reasons[1]["text"] == "↓ Loan has collateral lowers the PD"
    assert reasons[2]["direction"] == "raises"
