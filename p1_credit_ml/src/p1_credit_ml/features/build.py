"""Model features from the labelled loans in target.parquet.

Only fields known when the application is triaged are used (configs/column_classification.yaml).
TermInMonths is not used: it is rewritten for charged-off loans (docs/problem_statement.md
section 5).
Rare and unseen categories are grouped into "other", using counts from the training years only.
"""

from __future__ import annotations

import pandas as pd

# Raw columns that add_features reads from target.parquet.
RAW_COLUMNS = [
    "GrossApproval",
    "SBAGuaranteedApproval",
    "JobsSupported",
    "NaicsCode",
    "ProcessingMethod",
    "BusinessType",
    "BusinessAge",
    "FranchiseCode",
    "RevolverStatus",
    "CollateralInd",
]

NUMERIC = ["loan_amount", "guarantee_share", "jobs_supported"]
FLAGS = ["is_franchise", "is_revolver", "has_collateral"]  # 0 or 1
CATEGORICAL = ["naics_sector", "processing_method", "business_type", "business_age"]
FEATURES = NUMERIC + FLAGS + CATEGORICAL

# Categorical columns whose rare and unseen values are grouped into OTHER. Business age is not
# here: its mapping to four groups is fixed, not learned from counts.
GROUPED = ["naics_sector", "processing_method", "business_type"]
OTHER = "other"

# The four business age groups (docs/problem_statement.md section 5).
BUSINESS_AGE_GROUPS = ("startup", "2 years or less", "more than 2 years", OTHER)


def add_features(loans: pd.DataFrame) -> pd.DataFrame:
    """The FEATURES columns, in that order, for each loan in `loans` (which has RAW_COLUMNS).

    Keeps the index of `loans`, so the result lines up row for row. A missing NAICS code or
    business type stays missing here; apply_kept_categories turns it into OTHER.
    """
    return pd.DataFrame(
        {
            "loan_amount": loans["GrossApproval"],
            "guarantee_share": loans["SBAGuaranteedApproval"] / loans["GrossApproval"],
            "jobs_supported": loans["JobsSupported"],
            "is_franchise": loans["FranchiseCode"].notna().astype(int),
            "is_revolver": loans["RevolverStatus"].astype(int),
            "has_collateral": loans["CollateralInd"].astype(int),
            "naics_sector": loans["NaicsCode"].str[:2],
            "processing_method": loans["ProcessingMethod"],
            "business_type": loans["BusinessType"],
            "business_age": map_business_age(loans["BusinessAge"]),
        },
        index=loans.index,
    )[FEATURES]


def map_business_age(codes: pd.Series) -> pd.Series:
    """Map SBA business age codes, old coding (to FY2019) and new, to BUSINESS_AGE_GROUPS.

    "Less than 3 years old but at least 2" goes to "more than 2 years" (option A), and
    "Change of Ownership" also goes to "more than 2 years". Unanswered, missing and any code
    not listed go to OTHER.
    """
    groups = {
        "Existing, 5 or more years": "more than 2 years",
        "Less than 5 years old but at least 4": "more than 2 years",
        "Less than 4 years old but at least 3": "more than 2 years",
        "Less than 3 years old but at least 2": "more than 2 years",
        "New, Less than 1 Year old": "2 years or less",
        "Startup, Loan Funds will Open Business": "startup",
        "Existing or more than 2 years old": "more than 2 years",
        "New Business or 2 years or less": "2 years or less",
        "Change of Ownership": "more than 2 years",
    }
    return codes.map(groups).fillna(OTHER)


def fit_kept_categories(features: pd.DataFrame, min_count: int) -> dict[str, list[str]]:
    """For each column in GROUPED, the sorted categories with at least `min_count` training loans.

    `features` holds every split and has a `split` column. Only rows where split is "train"
    are counted, so validation and test loans cannot shape the grouping.
    """
    train = features[features["split"] == "train"]
    kept = {}
    for column in GROUPED:
        counts = train[column].value_counts()
        kept[column] = sorted(counts[counts >= min_count].index)
    return kept


def apply_kept_categories(features: pd.DataFrame, kept: dict[str, list[str]]) -> pd.DataFrame:
    """A copy of `features` where any GROUPED value not in `kept` becomes OTHER.

    That covers categories rare in training, categories never seen in training (for example a
    new SBA processing method) and missing values. `features` itself is not changed.
    """
    grouped = features.copy()
    for column, categories in kept.items():
        grouped[column] = grouped[column].where(grouped[column].isin(categories), OTHER)
    return grouped
