"""Population stability index (PSI): how far a later year's mix has moved from training.

PSI = sum over bins of (actual share - expected share) * ln(actual share / expected share).
Numeric values are cut at the training deciles; categories and flags use their own values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# A bin that is empty in one sample would make the log infinite; shares are floored at this.
MIN_SHARE = 1e-4
MISSING = "missing"


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    """PSI between two vectors of bin shares, in the same bin order (each sums to 1)."""
    e = np.clip(np.asarray(expected, dtype=float), MIN_SHARE, None)
    a = np.clip(np.asarray(actual, dtype=float), MIN_SHARE, None)
    return float(np.sum((a - e) * np.log(a / e)))


def bin_shares(train: pd.Series, later: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Share of each sample in each bin, both binned the same way from `train`.

    A numeric column with more than 10 distinct training values is cut at its training
    deciles. Anything else is binned by value. Missing values get a bin of their own.
    """
    if pd.api.types.is_numeric_dtype(train) and train.nunique() > 10:
        edges = np.unique(np.nanquantile(train, np.linspace(0.1, 0.9, 9)))
        labels = [bucket(s, edges) for s in (train, later)]
    else:
        labels = [s.astype("object").where(s.notna(), MISSING).astype(str) for s in (train, later)]
    bins = sorted(set(labels[0]) | set(labels[1]))
    expected = labels[0].value_counts(normalize=True).reindex(bins, fill_value=0)
    actual = labels[1].value_counts(normalize=True).reindex(bins, fill_value=0)
    return expected.to_numpy(), actual.to_numpy()


def bucket(values: pd.Series, edges: np.ndarray) -> pd.Series:
    """Bin index as a zero-padded string ('00' is below the first edge), or MISSING."""
    index = np.searchsorted(edges, values.to_numpy(), side="right")
    return pd.Series([f"{i:02d}" for i in index], index=values.index).where(values.notna(), MISSING)


def status(value: float, watch: float, review: float) -> str:
    if value > review:
        return "review"
    return "watch" if value > watch else "stable"
