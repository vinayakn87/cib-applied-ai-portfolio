"""Features on a few hand-made loans, and the rule that only training years shape the grouping."""

import pandas as pd
import pytest

from p1_credit_ml.features.build import (
    BUSINESS_AGE_GROUPS,
    FEATURES,
    GROUPED,
    OTHER,
    add_features,
    apply_kept_categories,
    fit_kept_categories,
    map_business_age,
)

LOANS = pd.DataFrame(
    {
        "GrossApproval": [100_000.0, 40_000.0],
        "SBAGuaranteedApproval": [75_000.0, 20_000.0],
        "JobsSupported": [5, 0],
        "NaicsCode": ["722511", None],
        "ProcessingMethod": ["Preferred Lenders Program", "SBA Express Program"],
        "BusinessType": ["CORPORATION", None],
        "BusinessAge": ["Startup, Loan Funds will Open Business", "Unanswered"],
        "FranchiseCode": ["S2341", None],
        "RevolverStatus": [False, True],
        "CollateralInd": [True, False],
    },
    index=[10, 11],
)


def test_add_features_builds_each_feature():
    features = add_features(LOANS)

    assert list(features.columns) == FEATURES
    assert list(features.index) == [10, 11]
    first, second = features.loc[10], features.loc[11]
    assert first["loan_amount"] == 100_000
    assert first["jobs_supported"] == 5
    assert first["guarantee_share"] == pytest.approx(0.75)
    assert second["guarantee_share"] == pytest.approx(0.5)
    assert first["naics_sector"] == "72"
    assert pd.isna(second["naics_sector"])
    assert first["processing_method"] == "Preferred Lenders Program"
    assert first["business_age"] == "startup"
    assert second["business_age"] == OTHER
    assert (first["is_franchise"], second["is_franchise"]) == (1, 0)
    assert (first["is_revolver"], second["is_revolver"]) == (0, 1)
    assert (first["has_collateral"], second["has_collateral"]) == (1, 0)


# Every business age code in the split years, old coding (to FY2019) then new.
@pytest.mark.parametrize(
    ("code", "group"),
    [
        ("Existing, 5 or more years", "more than 2 years"),
        ("Less than 5 years old but at least 4", "more than 2 years"),
        ("Less than 4 years old but at least 3", "more than 2 years"),
        ("Less than 3 years old but at least 2", "more than 2 years"),  # option A
        ("New, Less than 1 Year old", "2 years or less"),
        ("Startup, Loan Funds will Open Business", "startup"),
        ("Unanswered", OTHER),
        ("Existing or more than 2 years old", "more than 2 years"),
        ("New Business or 2 years or less", "2 years or less"),
        ("Change of Ownership", "more than 2 years"),
        (None, OTHER),
        ("A code SBA adds next year", OTHER),
    ],
)
def test_business_age_mapping(code, group):
    assert map_business_age(pd.Series([code])).tolist() == [group]
    assert group in BUSINESS_AGE_GROUPS


def grouped_frame(values: list[str | None], splits: list[str]) -> pd.DataFrame:
    """The same values in every GROUPED column, so each column can be checked the same way."""
    return pd.DataFrame({column: values for column in GROUPED} | {"split": splits})


def test_kept_categories_count_training_rows_only():
    # "A" has 3 training loans. "B" has 1 training loan but 5 in validation and test, so it is
    # kept only if validation or test rows are wrongly counted.
    features = grouped_frame(
        ["A", "A", "A", "B", "B", "B", "B", "B", "B"],
        ["train"] * 4 + ["validation"] * 3 + ["test"] * 2,
    )

    kept = fit_kept_categories(features, min_count=2)

    assert kept == {column: ["A"] for column in GROUPED}


def test_kept_categories_are_sorted_and_skip_missing():
    features = grouped_frame(["Z", "Z", "A", "A", None, None], ["train"] * 6)

    assert fit_kept_categories(features, min_count=2)["naics_sector"] == ["A", "Z"]


def test_rare_unseen_and_missing_values_become_other():
    kept = {column: ["Preferred Lenders Program"] for column in GROUPED}
    features = grouped_frame(
        ["Preferred Lenders Program", "Community Advantage RLOC", None], ["test"] * 3
    )

    grouped = apply_kept_categories(features, kept)

    for column in GROUPED:
        assert grouped[column].tolist() == ["Preferred Lenders Program", OTHER, OTHER]
    assert features["naics_sector"].tolist()[1] == "Community Advantage RLOC"  # input unchanged
