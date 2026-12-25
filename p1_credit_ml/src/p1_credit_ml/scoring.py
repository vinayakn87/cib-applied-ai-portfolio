"""Score applications with the saved model: PD, band, points and reasons.

Batch scoring (p1-evaluate, p1-explain) and the API call the same score_applications, on the
same raw SBA fields, so the two cannot disagree.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from optbinning import Scorecard

from p1_credit_ml.features.build import CATEGORICAL, add_features, apply_kept_categories
from p1_credit_ml.models.reasons import reason_codes
from p1_credit_ml.models.scorecard import calibrate, feature_points, used_features

FAST_TRACK = "FAST TRACK"
FULL_REVIEW = "FULL REVIEW"


def build_model(
    scorecard: Scorecard,
    calibration: dict[str, float],
    kept_categories: dict[str, list[str]],
    train_features: pd.DataFrame,
    cutoff: float,
    risk_limit: float,
    version: str,
    config_path: Path,
) -> dict:
    """Everything scoring needs, in one dict that is saved as one file.

    The reference points for the reasons are the average points each feature gave the
    training loans. The config hash ties a score to the settings that produced the model.
    """
    reference = feature_points(scorecard, train_features).mean()
    names = used_features(scorecard)
    return {
        "version": version,
        "config_hash": hashlib.sha256(config_path.read_bytes()).hexdigest()[:12],
        "scorecard": scorecard,
        "calibration": calibration,
        "kept_categories": kept_categories,
        "features": names,
        "points_reference": {name: float(reference[name]) for name in names},
        "splits": {
            name: [float(x) for x in scorecard.binning_process_.get_binned_variable(name).splits]
            for name in names
            if name not in CATEGORICAL
        },
        "cutoff": cutoff,
        "risk_limit": risk_limit,
    }


def save_model(model: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path, compress=3)


def load_model(path: Path) -> dict:
    """Load a model file written by save_model. Only load files this project wrote: joblib
    files can run code when loaded."""
    return joblib.load(path)


def score_applications(raw: pd.DataFrame, model: dict, with_reasons: bool = True) -> pd.DataFrame:
    """Score loans given as raw SBA fields (features.build.RAW_COLUMNS), one row each.

    Returns, with the index of `raw`: pd (calibrated), score (points), band, and when asked
    the reasons (a list of 3 dicts per loan, see models.reasons).
    """
    features = apply_kept_categories(add_features(raw), model["kept_categories"])
    scorecard = model["scorecard"]
    points = feature_points(scorecard, features)
    raw_pd = scorecard.predict_proba(features[model["features"]])[:, 1]
    pd_ = calibrate(raw_pd, model["calibration"])
    scored = pd.DataFrame(
        {
            "pd": pd_,
            "score": points.sum(axis=1).to_numpy(),
            "band": np.where(pd_ < model["cutoff"], FAST_TRACK, FULL_REVIEW),
        },
        index=raw.index,
    )
    if with_reasons:
        scored["reasons"] = [
            reason_codes(features.loc[i], points.loc[i], model["points_reference"], model["splits"])
            for i in raw.index
        ]
    return scored
