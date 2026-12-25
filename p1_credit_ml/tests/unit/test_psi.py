"""PSI on distributions with known answers."""

import math

import numpy as np
import pandas as pd
import pytest

from p1_credit_ml.monitoring.psi import MISSING, bin_shares, psi, status


def test_identical_distributions_have_zero_psi():
    assert psi([0.2, 0.3, 0.5], [0.2, 0.3, 0.5]) == 0.0


def test_two_bin_shift_by_hand():
    # (0.25 - 0.5) ln(0.25 / 0.5) + (0.75 - 0.5) ln(0.75 / 0.5)
    expected = -0.25 * math.log(0.5) + 0.25 * math.log(1.5)
    assert psi([0.5, 0.5], [0.25, 0.75]) == pytest.approx(expected)
    assert expected == pytest.approx(0.2747, abs=1e-4)


def test_psi_is_symmetric_and_handles_an_empty_bin():
    assert psi([0.5, 0.5], [0.25, 0.75]) == pytest.approx(psi([0.25, 0.75], [0.5, 0.5]))
    assert math.isfinite(psi([0.5, 0.5, 0.0], [0.4, 0.4, 0.2]))


def test_numeric_values_are_cut_at_training_deciles():
    rng = np.random.default_rng(0)
    train = pd.Series(rng.normal(size=20_000))

    same = psi(*bin_shares(train, pd.Series(rng.normal(size=20_000))))
    shifted = psi(*bin_shares(train, pd.Series(rng.normal(loc=1.0, size=20_000))))

    assert same < 0.01
    assert shifted > 0.25
    expected, _ = bin_shares(train, train)
    assert expected == pytest.approx(np.full(10, 0.1), abs=1e-3)


def test_categories_new_values_and_missing_get_their_own_bins():
    train = pd.Series(["a", "a", "b", None])
    later = pd.Series(["a", "c", "c", None])

    expected, actual = bin_shares(train, later)

    # Bins in sorted order: a, b, c, missing.
    assert sorted({"a", "b", "c", MISSING}) == ["a", "b", "c", MISSING]
    assert expected.tolist() == [0.5, 0.25, 0.0, 0.25]
    assert actual.tolist() == [0.25, 0.0, 0.5, 0.25]


def test_status_thresholds():
    assert status(0.05, 0.1, 0.25) == "stable"
    assert status(0.1, 0.1, 0.25) == "stable"
    assert status(0.2, 0.1, 0.25) == "watch"
    assert status(0.3, 0.1, 0.25) == "review"
