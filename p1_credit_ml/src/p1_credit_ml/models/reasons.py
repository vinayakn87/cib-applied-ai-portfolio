"""Reasons for a score: the three features that moved it most, in fixed plain-English text.

A feature's effect is its points for this loan minus the average points it gave training loans.
Fewer points than average raises the PD, more lowers it. The text comes from fixed templates,
so the same loan always gets the same reasons. No LLM is involved.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
import pandas as pd

from p1_credit_ml.features.build import OTHER

# 2-digit NAICS sectors (US Census Bureau, NAICS 2022).
NAICS_SECTORS = {
    "11": "agriculture, forestry, fishing and hunting",
    "21": "mining, quarrying, and oil and gas extraction",
    "22": "utilities",
    "23": "construction",
    "31": "manufacturing",
    "32": "manufacturing",
    "33": "manufacturing",
    "42": "wholesale trade",
    "44": "retail trade",
    "45": "retail trade",
    "48": "transportation and warehousing",
    "49": "transportation and warehousing",
    "51": "information",
    "52": "finance and insurance",
    "53": "real estate and rental and leasing",
    "54": "professional, scientific, and technical services",
    "55": "management of companies and enterprises",
    "56": "administrative and support and waste management services",
    "61": "educational services",
    "62": "health care and social assistance",
    "71": "arts, entertainment, and recreation",
    "72": "accommodation and food services",
    "81": "other services",
    "92": "public administration",
}

BUSINESS_AGE_TEXT = {
    "startup": "Startup: the loan opens the business",
    "2 years or less": "Business is 2 years old or less",
    "more than 2 years": "Business has run for more than 2 years",
    OTHER: "Business age not given",
}


def reason_codes(
    features: pd.Series,
    points: pd.Series,
    reference: dict[str, float],
    splits: dict[str, list[float]],
    n: int = 3,
) -> list[dict]:
    """The `n` features that moved one loan's score most, largest first.

    `features` and `points` are the loan's row from add_features and feature_points.
    `reference` is each feature's average points on the training years. `splits` holds the
    bin edges of the numeric features, used to describe the loan's bin.
    Each reason: feature, text ("↑ Loan amount under $12,650 raises the PD"), direction
    ("raises" or "lowers") and the points against the average.
    """
    gaps = points - pd.Series(reference)
    reasons = []
    for name in gaps.abs().sort_values(ascending=False, kind="stable").index[:n]:
        gap = float(gaps[name])
        direction = "raises" if gap < 0 else "lowers"
        arrow = "↑" if gap < 0 else "↓"
        description = describe(name, features[name], splits.get(name, []))
        reasons.append(
            {
                "feature": name,
                "text": f"{arrow} {description} {direction} the PD",
                "direction": direction,
                "points_vs_average": round(gap, 1),
            }
        )
    return reasons


def describe(name: str, value: object, splits: list[float]) -> str:
    """Plain-English text for one feature value; numeric values are shown as their bin."""
    if name == "loan_amount":
        return "Loan amount " + numeric_bin(value, splits, lambda x: f"${x:,.0f}")
    if name == "guarantee_share":
        return "SBA guarantee " + numeric_bin(value, splits, lambda x: f"{x:.0%}") + " of the loan"
    if name == "jobs_supported":
        return "Jobs supported " + numeric_bin(value, splits, lambda x: f"{math.ceil(x):,}")
    if name == "is_franchise":
        return "Franchise business" if value == 1 else "Not a franchise"
    if name == "is_revolver":
        return "Revolving line of credit" if value == 1 else "Term loan, not a line of credit"
    if name == "has_collateral":
        return "Loan has collateral" if value == 1 else "No collateral"
    if name == "naics_sector":
        if value in NAICS_SECTORS:
            return f"Industry: {NAICS_SECTORS[value]} (NAICS {value})"
        return "Industry: other or not given"
    if name == "processing_method":
        return "SBA processing method: " + ("other" if value == OTHER else str(value))
    if name == "business_type":
        return "Business type: " + str(value).lower()
    if name == "business_age":
        return BUSINESS_AGE_TEXT[value]
    raise ValueError(f"no text for feature {name}")


def numeric_bin(value: object, splits: list[float], fmt: Callable[[float], str]) -> str:
    """Describe the bin `value` falls in: bins are [edge, next edge), as in optbinning."""
    if value is None or pd.isna(value):
        return "not given"
    i = int(np.searchsorted(splits, value, side="right"))
    if i == 0:
        return f"under {fmt(splits[0])}"
    if i == len(splits):
        return f"{fmt(splits[-1])} or more"
    return f"{fmt(splits[i - 1])} to under {fmt(splits[i])}"
