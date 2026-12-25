"""Score the test year once, with everything fixed on training and validation, and report.

uv run task p1-evaluate   (after p1-scorecard)

Reads the model file, which holds the cut-off and the baseline threshold, and scores the raw
test-year loans through the same score_applications as the API. Nothing here is tuned.
Writes results/evaluation.md and results/fast_track_vs_default_rate.png, and logs an MLflow run.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.evaluation.business import (
    best_cutoff,
    bootstrap,
    calibration_table,
    fast_track,
    summary,
)
from p1_credit_ml.features.build import (
    RAW_COLUMNS,
    add_features,
    apply_kept_categories,
)
from p1_credit_ml.models.reasons import NAICS_SECTORS
from p1_credit_ml.models.scorecard import metrics
from p1_credit_ml.scoring import load_model, score_applications
from p1_credit_ml.tracking import start_tracking
from shared.config import load_typed_config

BLUE, ORANGE, INK, MUTED = "#257de0", "#f47230", "#191919", "#666666"
SIZE_BANDS = [0, 150_000, 350_000, 1_000_000, np.inf]
SIZE_LABELS = ["under $150k", "$150k to $350k", "$350k to $1m", "$1m and over"]

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config_path = parser.parse_args().config
config = load_typed_config(P1Config, config_path)
paths, policy = config.paths, config.policy
limit = policy.risk_limit

if not paths.model_file.exists():
    raise SystemExit("No model yet: run `uv run task p1-scorecard` first.")
model = load_model(paths.model_file)
loans = duckdb.sql(
    f"SELECT {', '.join(RAW_COLUMNS)}, is_default, split FROM '{paths.target_loans.as_posix()}' "
    "WHERE split IN ('validation', 'test')"
).df()

years = {"validation": str(config.split.validation), "test": str(config.split.test)}
data = {}
for name in years:
    raw = loans[loans["split"] == name].reset_index(drop=True)
    features = apply_kept_categories(add_features(raw), model["kept_categories"])
    scored = score_applications(raw, model, with_reasons=False)
    data[name] = {
        "pd": scored["pd"].to_numpy(),
        "band": scored["band"].to_numpy(),
        "y": raw["is_default"].to_numpy(),
        "amount": features["loan_amount"].to_numpy(),
        "existing": (features["business_age"] == "more than 2 years").to_numpy(),
        "features": features,
    }

test, valid = data["test"], data["validation"]
y = test["y"]
cutoff = model["cutoff"]
min_amount = model["baseline"]["min_loan_amount"]
model_chosen = fast_track(test["pd"], cutoff)
assert (model_chosen == (test["band"] == "FAST TRACK")).all()
base_cut = None if min_amount is None else -min_amount
baseline_chosen = fast_track(-test["amount"], base_cut, test["existing"])
model_test, base_test = summary(model_chosen, y), summary(baseline_chosen, y)
model_valid = summary(fast_track(valid["pd"], cutoff), valid["y"])
base_valid = summary(fast_track(-valid["amount"], base_cut, valid["existing"]), valid["y"])

boot = bootstrap(model_chosen, baseline_chosen, y, policy.bootstrap_samples, config.seed)
ci = boot.quantile([0.025, 0.975])
upper = ci.loc[0.975, "model_default_rate"]
risk_pass = bool(upper <= limit)
baseline_pass = bool(model_test["share"] > base_test["share"])
half_own_rate = y.mean() / 2


def pct(x: float, digits: int = 2) -> str:
    return "none" if pd.isna(x) else f"{x:.{digits}%}"


def interval(column: str, digits: int = 2) -> str:
    return f"{pct(ci.loc[0.025, column], digits)} to {pct(ci.loc[0.975, column], digits)}"


# Ranking against level: is a breach the model ranking worse, or every loan being riskier?
if model_test["default_rate"] <= half_own_rate:
    level_text = (
        f"The fast-track default rate ({pct(model_test['default_rate'])}) is below half of the "
        f"test year's own default rate ({pct(half_own_rate)}), so the ranking held. "
        + (
            ""
            if risk_pass
            else "The breach of the fixed limit comes from all loans being riskier: "
            f"the test year's default rate is {pct(y.mean())}, against {pct(valid['y'].mean())} "
            "in validation."
        )
    )
else:
    level_text = (
        f"The fast-track default rate ({pct(model_test['default_rate'])}) is above half of the "
        f"test year's own default rate ({pct(half_own_rate)}), so the ranking itself got worse."
    )

# Sensitivity: other risk limits, each with its own cut-off and threshold chosen on validation.
sensitivity_rows = []
for other in policy.sensitivity_limits:
    c = best_cutoff(valid["pd"], valid["y"], other)
    b = best_cutoff(-valid["amount"], valid["y"], other, valid["existing"])
    m = summary(fast_track(test["pd"], c), y)
    s = summary(fast_track(-test["amount"], b, test["existing"]), y)
    sensitivity_rows.append(
        f"| {other:.2%} | {pct(c) if c is not None else 'none'} | {m['share']:.1%} | "
        f"{pct(m['default_rate'])} | {'yes' if m['default_rate'] <= other else 'no'} | "
        f"{'none' if b is None else f'${-b:,.0f}'} | {s['share']:.1%} | {pct(s['default_rate'])} |"
    )

# Slices of the test year.
f = test["features"]
slices = {
    "business age": f["business_age"],
    "loan size": pd.cut(f["loan_amount"], SIZE_BANDS, right=False, labels=SIZE_LABELS).astype(str),
    "SBA processing method": f["processing_method"].where(
        f["processing_method"].map(f["processing_method"].value_counts()) >= 1_000,
        "all other methods",
    ),
    "loan type": np.where(f["is_revolver"] == 1, "revolving line", "term loan"),
    # Section 8 (fairness and proxies): groups that a feature could stand in for.
    "industry (NAICS sector)": f["naics_sector"].map(
        lambda v: NAICS_SECTORS.get(v, "other or not given")
    ),
    "business type": f["business_type"],
}
slice_rows = []
for dimension, group in slices.items():
    for value in pd.Series(group).value_counts().index:
        rows = (pd.Series(group) == value).to_numpy()
        s = summary(model_chosen[rows], y[rows])
        slice_rows.append(
            f"| {dimension} | {value} | {rows.sum():,} | {pct(y[rows].mean())} | "
            f"{s['share']:.1%} | {pct(s['default_rate'])} |"
        )

deciles = calibration_table(test["pd"], y)
decile_rows = [
    f"| {r.decile} | {r.loans:,} | {pct(r.predicted)} | {pct(r.observed)} |"
    for r in deciles.itertuples()
]
supporting = {name: metrics(d["y"], d["pd"]) for name, d in data.items()}
baseline_gini = {
    name: 2
    * metrics(d["y"], (~fast_track(-d["amount"], base_cut, d["existing"])).astype(float))["auc"]
    - 1
    for name, d in data.items()
}

# Chart: default rate among fast-tracked loans against the fast-track share, on the test year.
order = np.argsort(test["pd"], kind="stable")
model_share = np.arange(1, len(y) + 1) / len(y)
model_rate = np.cumsum(y[order]) / np.arange(1, len(y) + 1)
eligible = np.flatnonzero(test["existing"])
base_order = eligible[np.argsort(-test["amount"][eligible], kind="stable")]
base_share = np.arange(1, len(base_order) + 1) / len(y)
base_rate = np.cumsum(y[base_order]) / np.arange(1, len(base_order) + 1)
same_share = model_rate[round(base_test["share"] * len(y)) - 1]

fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
start, base_start = int(0.02 * len(y)), int(0.02 * len(y))
ax.plot(model_share[start:], model_rate[start:], color=BLUE, linewidth=2, label="Scorecard")
ax.plot(
    base_share[base_start:],
    base_rate[base_start:],
    color=ORANGE,
    linewidth=2,
    label="Baseline rule (existing business, larger loans first)",
)
ax.axhline(limit, color=MUTED, linewidth=1, linestyle="--")
ax.text(
    0.01,
    limit,
    f" risk limit {limit:.2%}",
    color=MUTED,
    va="bottom",
    fontsize=9,
    transform=ax.get_yaxis_transform(),
)
ax.scatter(
    [model_test["share"]],
    [model_test["default_rate"]],
    s=60,
    color=BLUE,
    zorder=3,
    edgecolor="white",
    linewidth=2,
)
ax.scatter(
    [base_test["share"]],
    [base_test["default_rate"]],
    s=60,
    color=ORANGE,
    zorder=3,
    edgecolor="white",
    linewidth=2,
)
ax.scatter(
    [base_test["share"]], [same_share], s=60, color=BLUE, zorder=3, edgecolor="white", linewidth=2
)
ax.annotate(
    f"Model cut-off: {model_test['share']:.0%} fast-tracked,\n"
    f"{model_test['default_rate']:.2%} default",
    (model_test["share"], model_test["default_rate"]),
    xytext=(10, -34),
    textcoords="offset points",
    fontsize=9,
    color=INK,
)
ax.annotate(
    f"Same share ({base_test['share']:.0%}): scorecard {same_share:.2%},\n"
    f"baseline {base_test['default_rate']:.2%}",
    (base_test["share"], same_share),
    xytext=(-150, 22),
    textcoords="offset points",
    fontsize=9,
    color=INK,
    arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.8},
)
ax.set_xlim(0, 1)
ax.set_ylim(0, max(0.03, float(model_rate[start:].max()) * 1.1))
ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=1))
ax.set_xlabel("Share of applications fast-tracked", color=MUTED)
ax.set_ylabel("Default rate among fast-tracked loans", color=MUTED)
ax.set_title(
    f"Test year {years['test']}: fast-track share against default rate",
    color=INK,
    loc="left",
    fontsize=11,
)
ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
for side in ["top", "right"]:
    ax.spines[side].set_visible(False)
for side in ["left", "bottom"]:
    ax.spines[side].set_color("#cccccc")
ax.tick_params(colors=MUTED)
ax.legend(frameon=False, loc="upper left", fontsize=9)
fig.tight_layout()
fig.savefig(paths.fast_track_chart)

verdict = "PASS" if risk_pass and baseline_pass else "FAIL"
loans_text = (
    f"Loans: {len(valid['y']):,} in {years['validation']} ({int(valid['y'].sum()):,} defaults, "
    f"{pct(valid['y'].mean())}), {len(y):,} in {years['test']} ({int(y.sum()):,} defaults, "
    f"{pct(y.mean())})."
)


def row(*cells: object) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


criteria = [
    row(
        "Risk limit: default rate among fast-tracked loans, upper end of the interval",
        f"{pct(upper)} (measured {pct(model_test['default_rate'])})",
        f"at most {pct(limit)}",
        "pass" if risk_pass else "fail",
    ),
    row(
        "Baseline: fast-track share, scorecard against baseline",
        f"{model_test['share']:.1%} against {base_test['share']:.1%}",
        "higher",
        "pass" if baseline_pass else "fail",
    ),
]
v, t = years["validation"], years["test"]
amount_text = "none" if min_amount is None else f"${min_amount:,.0f}"
operating = [
    row(
        "rule",
        "threshold",
        f"{v} share",
        f"{v} default rate",
        f"{t} share",
        f"{t} default rate",
        f"{t} share of all defaults",
    ),
    "|---|---|---|---|---|---|---|",
    row(
        "Scorecard",
        f"PD below {cutoff:.2%}",
        f"{model_valid['share']:.1%}",
        pct(model_valid["default_rate"]),
        f"{model_test['share']:.1%}",
        pct(model_test["default_rate"]),
        f"{model_test['share_of_defaults']:.1%}",
    ),
    row(
        "Baseline",
        f"existing business, loan above {amount_text}",
        f"{base_valid['share']:.1%}",
        pct(base_valid["default_rate"]),
        f"{base_test['share']:.1%}",
        pct(base_test["default_rate"]),
        f"{base_test['share_of_defaults']:.1%}",
    ),
]
sensitivity_header = row(
    "risk limit",
    "scorecard cut-off",
    "scorecard share",
    "scorecard default rate",
    "measured rate within limit",
    "baseline threshold",
    "baseline share",
    "baseline default rate",
)
supporting_rows = [
    row(
        f"Scorecard {label}",
        f"{supporting['validation'][key]:.4f}",
        f"{supporting['test'][key]:.4f}",
    )
    for key, label in [("auc", "AUC"), ("gini", "Gini"), ("ks", "KS"), ("brier", "Brier score")]
] + [
    row(
        "Baseline Gini (two groups: fast track or not)",
        f"{baseline_gini['validation']:.4f}",
        f"{baseline_gini['test']:.4f}",
    )
]
report = f"""# Evaluation: test year {years["test"]}

{config.summary()}

The test year is scored once, with the model file from p1-scorecard: bins, points,
calibration, the cut-off (PD below {cutoff:.2%}) and the baseline's threshold were all fixed on
the training and validation years. Model version {model["version"]}, config hash
{model["config_hash"]}. Intervals are 95% bootstrap intervals ({policy.bootstrap_samples:,}
resamples of the test loans, seed {config.seed}). The risk limit, {pct(limit)}, was approved by
{policy.approved_by} on {policy.approved_on}, before the test year was scored.

## Result: {verdict}

| criterion | result | target | |
|---|---|---|---|
{chr(10).join(criteria)}

- Scorecard fast-track share: {model_test["share"]:.1%} ({interval("model_share", 1)}),
  default rate among them {pct(model_test["default_rate"])} ({interval("model_default_rate")}).
- Baseline fast-track share: {base_test["share"]:.1%} ({interval("baseline_share", 1)}),
  default rate among them {pct(base_test["default_rate"])} ({interval("baseline_default_rate")}).
- Difference in fast-track share: {(model_test["share"] - base_test["share"]) * 100:+.1f}
  percentage points ({ci.loc[0.025, "share_difference"] * 100:.1f} to
  {ci.loc[0.975, "share_difference"] * 100:.1f}).

**Ranking against level.** {level_text}

![Fast-track share against default rate](fast_track_vs_default_rate.png)

## Operating points

{chr(10).join(operating)}

{loans_text}

## Sensitivity to the risk limit

For information, not part of pass or fail. Each limit gets its own cut-off and threshold,
chosen on validation.

{sensitivity_header}
|---|---|---|---|---|---|---|---|
{chr(10).join(sensitivity_rows)}

## Slices of the test year

Scorecard at the fixed cut-off.

| slice | group | loans | default rate | fast-track share | fast-track default rate |
|---|---|---|---|---|---|
{chr(10).join(slice_rows)}

## Calibration on the test year

| PD decile | loans | predicted | observed |
|---|---|---|---|
{chr(10).join(decile_rows)}

Mean predicted PD {pct(test["pd"].mean())}, observed {pct(y.mean())}. The calibration was fitted
on {years["validation"]}.

## Supporting metrics

| | {years["validation"]} | {years["test"]} |
|---|---|---|
{chr(10).join(supporting_rows)}

PSI of the score and features: `results/psi_report.md`.
"""

start_tracking(paths.mlruns_dir)
with mlflow.start_run(run_name="evaluation"):
    mlflow.log_params(
        {
            "model_version": model["version"],
            "config_hash": model["config_hash"],
            "test_years": years["test"],
            "risk_limit": limit,
            "cutoff": cutoff,
        }
    )
    mlflow.log_metrics(
        {
            "test_fast_track_share": model_test["share"],
            "test_fast_track_default_rate": model_test["default_rate"],
            "test_fast_track_default_rate_upper": float(upper),
            "test_baseline_share": base_test["share"],
            "test_auc": supporting["test"]["auc"],
            "test_brier": supporting["test"]["brier"],
            "passed": float(risk_pass and baseline_pass),
        }
    )
    paths.evaluation_report.write_bytes(report.encode())
    for artifact in [paths.evaluation_report, paths.fast_track_chart]:
        mlflow.log_artifact(str(artifact))

print(report)
