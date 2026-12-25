"""Scorecard metrics on hand-checked cases, and a scorecard fitted on synthetic loans."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from p1_credit_ml.config import P1Config
from p1_credit_ml.features.build import FEATURES
from p1_credit_ml.models.scorecard import fit_scorecard, metrics, used_features
from shared.config import load_typed_config

CONFIG = load_typed_config(P1Config, Path(__file__).parents[2] / "configs" / "base.yaml")


def test_metrics_perfect_ranking():
    result = metrics(np.array([0, 0, 1, 1]), np.array([0.1, 0.2, 0.8, 0.9]))

    assert result == pytest.approx({"auc": 1.0, "gini": 1.0, "ks": 1.0, "brier": 0.025})


def test_metrics_partial_ranking():
    # Defaults scored 0.2 and 0.4, non-defaults 0.1 and 0.3: 3 of 4 pairs ranked right.
    # Brier: (0.1^2 + 0.8^2 + 0.3^2 + 0.6^2) / 4 = 0.275.
    result = metrics(np.array([0, 1, 0, 1]), np.array([0.1, 0.2, 0.3, 0.4]))

    assert result == pytest.approx({"auc": 0.75, "gini": 0.5, "ks": 0.5, "brier": 0.275})


def synthetic_loans(n: int, seed: int) -> pd.DataFrame:
    """Loans where startups, small loans and low guarantee shares default more often."""
    rng = np.random.default_rng(seed)
    loans = pd.DataFrame(
        {
            "loan_amount": rng.uniform(10_000, 1_000_000, n),
            "guarantee_share": rng.uniform(0.5, 0.9, n),
            "jobs_supported": rng.integers(0, 50, n),
            "is_franchise": rng.integers(0, 2, n),
            "is_revolver": rng.integers(0, 2, n),
            "has_collateral": rng.integers(0, 2, n),
            "naics_sector": rng.choice(["44", "72", "54", "other"], n),
            "processing_method": rng.choice(["Preferred Lenders Program", "other"], n),
            "business_type": rng.choice(["CORPORATION", "INDIVIDUAL"], n),
            "business_age": rng.choice(["startup", "2 years or less", "more than 2 years"], n),
        }
    )
    risk = (
        -3.5
        + 1.0 * (loans["business_age"] == "startup")
        + 0.8 * (loans["loan_amount"] < 150_000)
        - 2.0 * (loans["guarantee_share"] - 0.7)
    )
    loans["is_default"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-risk))).astype(int)
    return loans


def test_fit_scorecard_ranks_risk():
    train = synthetic_loans(20_000, seed=1)
    holdout = synthetic_loans(5_000, seed=2)

    scorecard = fit_scorecard(train, CONFIG.scorecard)
    pd_ = scorecard.predict_proba(holdout[used_features(scorecard)])[:, 1]

    assert pd_.shape == (5_000,)
    assert ((pd_ > 0) & (pd_ < 1)).all()
    assert metrics(holdout["is_default"].to_numpy(), pd_)["auc"] > 0.6
    startup = holdout["business_age"] == "startup"
    assert pd_[startup].mean() > pd_[~startup].mean()
    assert set(scorecard.table(style="detailed")["Variable"]) <= set(FEATURES)


def test_excluded_features_are_left_out():
    settings = CONFIG.scorecard.model_copy(update={"excluded_features": ("is_franchise",)})
    scorecard = fit_scorecard(synthetic_loans(5_000, seed=3), settings)

    assert used_features(scorecard) == [name for name in FEATURES if name != "is_franchise"]
    assert "is_franchise" not in set(scorecard.table(style="detailed")["Variable"])


def test_unknown_excluded_feature_is_an_error():
    settings = CONFIG.scorecard.model_copy(update={"excluded_features": ("no_such_feature",)})

    with pytest.raises(ValueError, match="no_such_feature"):
        fit_scorecard(synthetic_loans(100, seed=4), settings)
