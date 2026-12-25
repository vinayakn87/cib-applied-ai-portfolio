"""Points scorecard: optimal binning, weight of evidence and logistic regression (optbinning).

The traditional bank model, shown next to the gradient-boosted model for comparison.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from optbinning import BinningProcess, Scorecard
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve

from p1_credit_ml.config import ScorecardSettings
from p1_credit_ml.features.build import CATEGORICAL, FEATURES


def fit_scorecard(train: pd.DataFrame, settings: ScorecardSettings) -> Scorecard:
    """Fit the binning and the scorecard on `train` (FEATURES columns plus is_default).

    Pass training rows only: the bins, their WoE and the coefficients all come from this frame.
    """
    binning = BinningProcess(
        variable_names=FEATURES,
        categorical_variables=CATEGORICAL,
        min_bin_size=settings.min_bin_size,
        max_n_bins=settings.max_n_bins,
    )
    scorecard = Scorecard(
        binning_process=binning,
        estimator=LogisticRegression(),
        scaling_method="pdo_odds",
        scaling_method_params={
            "pdo": settings.pdo,
            "odds": settings.odds,
            "scorecard_points": settings.scorecard_points,
        },
    )
    return scorecard.fit(train[FEATURES], train["is_default"])


def metrics(y: np.ndarray, pd_: np.ndarray) -> dict[str, float]:
    """AUC, Gini, KS and Brier score of default probabilities `pd_` against `y` (1 = default).

    Keys: "auc", "gini", "ks", "brier". Gini = 2 * AUC - 1; KS is the largest gap between the
    true positive and false positive rates over all cut-offs.
    """
    auc = roc_auc_score(y, pd_)
    fpr, tpr, _ = roc_curve(y, pd_)
    return {
        "auc": float(auc),
        "gini": float(2 * auc - 1),
        "ks": float(np.max(tpr - fpr)),
        "brier": float(brier_score_loss(y, pd_)),
    }
