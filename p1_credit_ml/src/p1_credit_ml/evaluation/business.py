"""The triage view: fast-track share, default rate among fast-tracked loans, and the cut-off.

A loan is fast-tracked when it is eligible and its risk is below the cut-off. For the model,
risk is the PD and every loan is eligible. For the baseline rule, risk is minus the loan
amount (larger loans first) and only businesses running for more than 2 years are eligible.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def best_cutoff(
    risk: np.ndarray, y: np.ndarray, limit: float, eligible: np.ndarray | None = None
) -> float | None:
    """The cut-off giving the largest fast-track share whose default rate is within `limit`.

    Fast track means eligible and risk < cut-off. Candidate cut-offs fall between distinct risk
    values, so tied loans are always on the same side. Returns the smallest risk value left
    out (inf if every eligible loan fits), or None if no cut-off keeps within the limit.
    """
    eligible = np.ones(len(risk), dtype=bool) if eligible is None else eligible
    groups = (
        pd.DataFrame({"risk": risk[eligible], "y": y[eligible]})
        .groupby("risk")["y"]
        .agg(["size", "sum"])
        .sort_index()
    )
    rate = groups["sum"].cumsum() / groups["size"].cumsum()
    within = np.flatnonzero(rate.to_numpy() <= limit)
    if len(within) == 0:
        return None
    last = within[-1]
    return float(groups.index[last + 1]) if last + 1 < len(groups) else float("inf")


def fast_track(
    risk: np.ndarray, cutoff: float | None, eligible: np.ndarray | None = None
) -> np.ndarray:
    """True for each loan that is fast-tracked at `cutoff` (None: no loan is)."""
    if cutoff is None:
        return np.zeros(len(risk), dtype=bool)
    chosen = risk < cutoff
    return chosen if eligible is None else chosen & eligible


def summary(chosen: np.ndarray, y: np.ndarray) -> dict[str, float]:
    """Fast-track share, default rate among fast-tracked loans (nan if none), and the share of
    all defaults that they hold."""
    n_chosen = int(chosen.sum())
    return {
        "share": n_chosen / len(chosen),
        "default_rate": float(y[chosen].mean()) if n_chosen else float("nan"),
        "share_of_defaults": float(y[chosen].sum() / y.sum()) if y.sum() else float("nan"),
    }


def bootstrap(
    model_chosen: np.ndarray, baseline_chosen: np.ndarray, y: np.ndarray, samples: int, seed: int
) -> pd.DataFrame:
    """Resample the loans with replacement, with the cut-offs fixed, `samples` times.

    One row per resample: the model's and the baseline's fast-track share and default rate,
    and the share difference. Both use the same resample, so the difference is paired.
    """
    rng = np.random.default_rng(seed)
    n = len(y)
    rows = []
    for _ in range(samples):
        i = rng.integers(0, n, n)
        m, b, d = model_chosen[i], baseline_chosen[i], y[i]
        rows.append(
            {
                "model_share": m.mean(),
                "model_default_rate": d[m].mean() if m.any() else np.nan,
                "baseline_share": b.mean(),
                "baseline_default_rate": d[b].mean() if b.any() else np.nan,
                "share_difference": m.mean() - b.mean(),
            }
        )
    return pd.DataFrame(rows)


def calibration_table(pd_: np.ndarray, y: np.ndarray, groups: int = 10) -> pd.DataFrame:
    """Predicted against observed default rate by PD decile (decile 1 is the lowest PD)."""
    decile = pd.qcut(pd.Series(pd_).rank(method="first"), groups, labels=False) + 1
    frame = pd.DataFrame({"decile": decile, "pd": pd_, "y": y})
    return (
        frame.groupby("decile")
        .agg(loans=("y", "size"), predicted=("pd", "mean"), observed=("y", "mean"))
        .reset_index()
    )
