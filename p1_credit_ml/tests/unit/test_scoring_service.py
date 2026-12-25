"""The saved model, batch scoring and the API, on a scorecard fitted to synthetic raw loans.

The API and batch scoring must give the same PD for the same loan, because both call
score_applications.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from p1_credit_ml.config import P1Config
from p1_credit_ml.features.build import (
    RAW_COLUMNS,
    add_features,
    apply_kept_categories,
)
from p1_credit_ml.models.scorecard import (
    calibrate,
    feature_points,
    fit_calibration,
    fit_scorecard,
    used_features,
)
from p1_credit_ml.scoring import FAST_TRACK, build_model, load_model, save_model, score_applications
from p1_credit_ml.service import Application, create_app, to_raw
from shared.config import load_typed_config

CONFIG_PATH = Path(__file__).parents[2] / "configs" / "base.yaml"
CONFIG = load_typed_config(P1Config, CONFIG_PATH)
KEPT = {
    "naics_sector": ["44", "54", "72"],
    "processing_method": ["Preferred Lenders Program", "SBA Express Program"],
    "business_type": ["CORPORATION", "INDIVIDUAL"],
}
EXAMPLE = Application.model_config["json_schema_extra"]["example"]


def raw_loans(n: int, seed: int) -> pd.DataFrame:
    """Raw SBA-shaped loans where startups and small loans default more often."""
    rng = np.random.default_rng(seed)
    amount = rng.uniform(10_000, 2_000_000, n).round(-2)
    loans = pd.DataFrame(
        {
            "GrossApproval": amount,
            "SBAGuaranteedApproval": amount * rng.choice([0.5, 0.75, 0.85], n),
            "JobsSupported": rng.integers(0, 40, n),
            "NaicsCode": rng.choice(["445110", "541110", "722511", "238220"], n),
            "ProcessingMethod": rng.choice(["Preferred Lenders Program", "SBA Express Program"], n),
            "BusinessType": rng.choice(["CORPORATION", "INDIVIDUAL"], n),
            "BusinessAge": rng.choice(
                [
                    "Startup, Loan Funds will Open Business",
                    "Existing or more than 2 years old",
                    "New Business or 2 years or less",
                ],
                n,
            ),
            "FranchiseCode": rng.choice([None, "S1234"], n, p=[0.9, 0.1]),
            "RevolverStatus": rng.integers(0, 2, n),
            "CollateralInd": rng.integers(0, 2, n).astype(bool),
        }
    )
    risk = (
        -3.5
        + 1.0 * loans["BusinessAge"].str.startswith("Startup")
        + 1.0 * (loans["GrossApproval"] < 150_000)
    )
    loans["is_default"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-risk))).astype(int)
    return loans


@pytest.fixture(scope="module")
def model() -> dict:
    train_raw, valid_raw = raw_loans(20_000, seed=1), raw_loans(5_000, seed=2)
    train = apply_kept_categories(add_features(train_raw), KEPT)
    train["is_default"] = train_raw["is_default"]
    scorecard = fit_scorecard(train, CONFIG.scorecard)
    valid = apply_kept_categories(add_features(valid_raw), KEPT)
    calibration = fit_calibration(
        scorecard.predict_proba(valid[used_features(scorecard)])[:, 1],
        valid_raw["is_default"].to_numpy(),
    )
    return build_model(scorecard, calibration, KEPT, train, 0.05, 0.02, "test", CONFIG_PATH)


def test_feature_points_add_up_to_the_score(model):
    features = apply_kept_categories(add_features(raw_loans(200, seed=3)), KEPT)
    points = feature_points(model["scorecard"], features)

    names = used_features(model["scorecard"])
    assert list(points.columns) == names == model["features"]
    assert np.allclose(points.sum(axis=1), model["scorecard"].score(features[names]))


def test_calibration_keeps_the_order_and_fixes_the_level():
    rng = np.random.default_rng(0)
    true_pd = rng.uniform(0.01, 0.2, 50_000)
    y = (rng.uniform(size=50_000) < true_pd).astype(int)
    too_low = true_pd / 2

    calibration = fit_calibration(too_low, y)
    fixed = calibrate(too_low, calibration)

    assert (np.argsort(fixed) == np.argsort(too_low)).all()
    assert fixed.mean() == pytest.approx(y.mean(), abs=0.002)


def test_batch_scores(model):
    scored = score_applications(raw_loans(500, seed=4), model)

    assert list(scored.columns) == ["pd", "score", "band", "reasons"]
    assert ((scored["pd"] > 0) & (scored["pd"] < 1)).all()
    assert ((scored["band"] == FAST_TRACK) == (scored["pd"] < model["cutoff"])).all()
    assert all(len(r) == 3 for r in scored["reasons"])
    startup = raw_loans(500, seed=4)["BusinessAge"].str.startswith("Startup")
    assert scored.loc[startup, "pd"].mean() > scored.loc[~startup, "pd"].mean()


def test_model_file_round_trip(model, tmp_path):
    save_model(model, tmp_path / "model.joblib")
    loaded = load_model(tmp_path / "model.joblib")
    loans = raw_loans(50, seed=5)

    assert np.allclose(
        score_applications(loans, loaded, with_reasons=False)["pd"],
        score_applications(loans, model, with_reasons=False)["pd"],
    )
    assert loaded["config_hash"] == model["config_hash"]


def test_api_matches_batch_scoring(model):
    client = TestClient(create_app(model))
    loans = raw_loans(5, seed=6)
    batch = score_applications(loans, model, with_reasons=False)

    for i, row in loans.iterrows():
        body = {
            "application_id": f"loan-{i}",
            "loan_amount": row["GrossApproval"],
            "sba_guaranteed_amount": row["SBAGuaranteedApproval"],
            "jobs_supported": int(row["JobsSupported"]),
            "naics_code": row["NaicsCode"],
            "processing_method": row["ProcessingMethod"],
            "business_type": row["BusinessType"],
            "business_age": row["BusinessAge"],
            "franchise_code": row["FranchiseCode"],
            "is_revolver": bool(row["RevolverStatus"]),
            "has_collateral": bool(row["CollateralInd"]),
        }
        response = client.post("/score", json=body)

        assert response.status_code == 200
        result = response.json()
        assert result["pd"] == pytest.approx(batch.loc[i, "pd"], abs=1e-5)
        assert result["band"] == batch.loc[i, "band"]
        assert len(result["reasons"]) == 3
        assert result["model_version"] == "test"


def test_api_health_example_and_bad_input(model):
    client = TestClient(create_app(model))

    assert client.get("/health").json() == {"status": "ok", "model_version": "test"}
    assert client.post("/score", json=EXAMPLE).status_code == 200
    too_much = EXAMPLE | {"sba_guaranteed_amount": EXAMPLE["loan_amount"] + 1}
    assert client.post("/score", json=too_much).status_code == 422
    assert client.post("/score", json=EXAMPLE | {"loan_amount": -5}).status_code == 422
    assert client.post("/score", json=EXAMPLE | {"unknown_field": 1}).status_code == 422


def test_missing_and_unknown_values_are_scored(model):
    application = Application(
        loan_amount=80_000,
        sba_guaranteed_amount=40_000,
        jobs_supported=0,
        naics_code=None,
        processing_method="A program the model never saw",
        business_type=None,
        business_age=None,
        is_revolver=True,
        has_collateral=False,
    )
    raw = to_raw(application)

    assert list(raw.columns) == RAW_COLUMNS
    scored = score_applications(raw, model)
    assert 0 < scored["pd"].iloc[0] < 1
    # "other" never occurs in this synthetic training data, so the binning has not seen it.
    features = apply_kept_categories(add_features(raw), KEPT)
    assert scored["score"].iloc[0] == pytest.approx(
        model["scorecard"].score(features[model["features"]])[0]
    )
