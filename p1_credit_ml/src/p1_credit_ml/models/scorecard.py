"""Points scorecard: optimal binning, weight of evidence and logistic regression (optbinning).

This is the model. Its PD is calibrated on the validation year (Platt scaling), and each
feature's points explain the score exactly, because the points add up to it.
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

    Uses every feature except settings.excluded_features. Pass training rows only: the bins,
    their WoE and the coefficients all come from this frame.
    """
    unknown = set(settings.excluded_features) - set(FEATURES)
    if unknown:
        raise ValueError(f"excluded_features not in FEATURES: {sorted(unknown)}")
    names = [name for name in FEATURES if name not in settings.excluded_features]
    binning = BinningProcess(
        variable_names=names,
        categorical_variables=[name for name in CATEGORICAL if name in names],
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
    return scorecard.fit(train[names], train["is_default"])


def used_features(scorecard: Scorecard) -> list[str]:
    """The features a fitted scorecard uses, in its order."""
    return list(scorecard.binning_process_.variable_names)


def logit(p: np.ndarray) -> np.ndarray:
    return np.log(p / (1 - p))


def fit_calibration(raw_pd: np.ndarray, y: np.ndarray) -> dict[str, float]:
    """Platt scaling: a logistic regression of the outcome on the log-odds of the raw PD.

    Two numbers, a slope and an intercept. The slope corrects how spread out the PDs are, the
    intercept their level. Fit on the validation year only. Ranking is unchanged (slope > 0).
    """
    platt = LogisticRegression(C=1e6).fit(logit(raw_pd).reshape(-1, 1), y)
    return {"slope": float(platt.coef_[0][0]), "intercept": float(platt.intercept_[0])}


def calibrate(raw_pd: np.ndarray, calibration: dict[str, float]) -> np.ndarray:
    z = calibration["slope"] * logit(raw_pd) + calibration["intercept"]
    return 1 / (1 + np.exp(-z))


def feature_points(scorecard: Scorecard, features: pd.DataFrame) -> pd.DataFrame:
    """The points each feature gives each loan: one column per feature, same index as `features`.

    Each loan's bin comes from the fitted binning, and its points from the scorecard table, so
    the columns add up to scorecard.score(). More points mean lower risk. A category the
    binning never saw gets index -1; optbinning scores it with WoE 0, the same points as the
    "Missing" bin, so it gets those points here too.
    """
    table = scorecard.table(style="detailed")
    keys = zip(table["Variable"], table["Bin id"], strict=True)
    points = dict(zip(keys, table["Points"], strict=True))
    # Categorical bins hold arrays of categories, so compare as text.
    missing = table[table["Bin"].astype(str) == "Missing"].set_index("Variable")["Bin id"]
    names = used_features(scorecard)
    bins = scorecard.binning_process_.transform(features[names], metric="indices")
    return pd.DataFrame(
        {
            name: [points[(name, missing[name] if i == -1 else i)] for i in bins[name]]
            for name in names
        },
        index=features.index,
    )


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
