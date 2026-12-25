"""The committed model file serves the committed example applications, as a reviewer would run.

Both files are written by the pipeline (p1-scorecard, p1-explain) and committed, so this test
needs no SBA data. It checks the API answers each example with the PD and reasons that
results/reason_examples.md shows.
"""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from p1_credit_ml.scoring import load_model
from p1_credit_ml.service import create_app

P1 = Path(__file__).parents[2]
MODEL = P1 / "artifacts" / "model.joblib"
EXAMPLES = P1 / "examples" / "applications.json"
REPORT = P1 / "results" / "reason_examples.md"

pytestmark = pytest.mark.skipif(not MODEL.exists(), reason="no committed model yet")


def test_committed_model_scores_the_examples_as_reported():
    client = TestClient(create_app(load_model(MODEL)))
    report = REPORT.read_text(encoding="utf-8")
    reported_pds = re.findall(r"Probability of default within \d+ months:\s+([\d.]+)%", report)

    applications = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    assert len(applications) == len(reported_pds) == 5
    for application, reported in zip(applications, reported_pds, strict=True):
        response = client.post("/score", json=application)

        assert response.status_code == 200, response.text
        result = response.json()
        assert f"{result['pd']:.2%}" == f"{reported}%"
        assert len(result["reasons"]) == 3
        assert all(r["text"] in report for r in result["reasons"])


def test_committed_model_points_follow_the_woe():
    """More points must mean a lower-risk bin for every feature (configs/base.yaml,
    excluded_features)."""
    table = load_model(MODEL)["scorecard"].table(style="detailed")
    table = table[~table["Bin"].astype(str).isin(["Special", "Missing"])]

    disagree = [
        name for name, rows in table.groupby("Variable") if rows["WoE"].corr(rows["Points"]) <= 0
    ]
    assert disagree == []
