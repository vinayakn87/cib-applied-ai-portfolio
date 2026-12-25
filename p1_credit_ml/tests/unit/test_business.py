"""Cut-off search, fast-track summary, bootstrap and calibration table on hand-checked cases."""

import numpy as np
import pytest

from p1_credit_ml.evaluation.business import (
    best_cutoff,
    bootstrap,
    calibration_table,
    fast_track,
    summary,
)

# Risk 1..6 (lower is safer); defaults at risk 3 and 6.
RISK = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
Y = np.array([0, 0, 1, 0, 0, 1])


def test_best_cutoff_takes_the_largest_share_within_the_limit():
    # Cumulative default rates: 0, 0, 1/3, 1/4, 1/5, 2/6. Within 0.25: up to risk 5 (5 loans),
    # even though stopping at risk 3 breaches: the largest share within the limit wins.
    assert best_cutoff(RISK, Y, limit=0.25) == 6.0
    assert fast_track(RISK, 6.0).sum() == 5


def test_best_cutoff_none_and_everything():
    assert best_cutoff(RISK, np.ones(6, dtype=int), limit=0.5) is None
    assert best_cutoff(RISK, Y, limit=0.5) == float("inf")
    assert fast_track(RISK, None).sum() == 0


def test_tied_loans_stay_on_the_same_side():
    risk = np.array([1.0, 2.0, 2.0, 3.0])
    y = np.array([0, 0, 1, 1])
    # Cumulative rates by distinct risk: 0, 1/3, 2/4. The limit 0.3 allows only the first loan;
    # the two risk-2 loans are not split.
    assert best_cutoff(risk, y, limit=0.3) == 2.0
    assert fast_track(risk, 2.0).tolist() == [True, False, False, False]


def test_eligible_loans_only():
    eligible = np.array([False, True, True, True, True, True])
    # Without loan 1: cumulative rates 0, 1/2, 1/3, 1/4, 2/5. Within 0.25: up to risk 5.
    assert best_cutoff(RISK, Y, limit=0.25, eligible=eligible) == 6.0
    assert fast_track(RISK, 6.0, eligible).tolist() == [False, True, True, True, True, False]


def test_summary():
    chosen = np.array([True, True, True, False, False, False])
    assert summary(chosen, Y) == pytest.approx(
        {"share": 0.5, "default_rate": 1 / 3, "share_of_defaults": 0.5}
    )
    assert np.isnan(summary(np.zeros(6, dtype=bool), Y)["default_rate"])


def test_bootstrap_is_seeded_and_paired():
    rng = np.random.default_rng(0)
    y = (rng.uniform(size=2_000) < 0.05).astype(int)
    model = rng.uniform(size=2_000) < 0.6
    baseline = rng.uniform(size=2_000) < 0.3

    first = bootstrap(model, baseline, y, samples=200, seed=7)
    again = bootstrap(model, baseline, y, samples=200, seed=7)

    assert first.equals(again)
    assert len(first) == 200
    difference = first["model_share"] - first["baseline_share"]
    assert np.allclose(first["share_difference"], difference)
    assert first["model_share"].mean() == pytest.approx(model.mean(), abs=0.01)


def test_calibration_table():
    pd_ = np.linspace(0.01, 0.10, 100)
    y = np.r_[np.zeros(90, dtype=int), np.ones(10, dtype=int)]

    table = calibration_table(pd_, y)

    assert table["decile"].tolist() == list(range(1, 11))
    assert (table["loans"] == 10).all()
    assert table["observed"].tolist() == [0.0] * 9 + [1.0]
    assert table["predicted"].is_monotonic_increasing
