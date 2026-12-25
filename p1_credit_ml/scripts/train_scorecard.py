"""Fit the scorecard on the training years; calibrate it and fix the cut-offs on validation.

uv run task p1-scorecard   (after p1-features)

Everything decided here uses training and validation years only: the bins and points, the
calibration, the model's cut-off and the baseline rule's threshold. They are saved in one
model file (artifacts/model.joblib), which p1-evaluate scores the test year with and the API
serves. Writes results/scorecard.md and results/scorecard_table.csv and logs an MLflow run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb
import mlflow
import numpy as np
import pandas as pd

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.data.profile import md_table
from p1_credit_ml.evaluation.business import (
    best_cutoff,
    calibration_table,
    fast_track,
    summary,
)
from p1_credit_ml.models.scorecard import (
    calibrate,
    fit_calibration,
    fit_scorecard,
    metrics,
    used_features,
)
from p1_credit_ml.scoring import build_model, save_model
from p1_credit_ml.tracking import start_tracking
from shared.config import load_typed_config

sys.stdout.reconfigure(
    encoding="utf-8"
)  # reports use arrows; Windows consoles may default to cp1252

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config_path = parser.parse_args().config
config = load_typed_config(P1Config, config_path)
paths, limit = config.paths, config.policy.risk_limit

if not paths.features.exists():
    raise SystemExit("No features yet: run `uv run task p1-features` first.")
features = pd.read_parquet(paths.features)
train = features[features["split"] == "train"]
valid = features[features["split"] == "validation"]
y_valid = valid["is_default"].to_numpy()
existing = (valid["business_age"] == "more than 2 years").to_numpy()


def pct(x: float) -> str:
    return "none" if pd.isna(x) else f"{x:.2%}"


start_tracking(paths.mlruns_dir)
with mlflow.start_run(run_name="scorecard") as run:
    # Sign check: fit once with every feature. In a WoE scorecard every coefficient should have
    # the same sign, so that more points always means a lower-risk bin. A feature whose sign
    # flips (usually because another feature carries the same information) gives reasons that
    # point the wrong way; configs/base.yaml leaves such features out.
    full = fit_scorecard(train, config.scorecard.model_copy(update={"excluded_features": ()}))
    full_table = full.table(style="detailed")
    full_table = full_table[~full_table["Bin"].astype(str).isin(["Special", "Missing"])]
    sign_rows = []
    for name, rows in full_table.groupby("Variable", sort=False):
        agrees = rows["WoE"].corr(rows["Points"]) > 0
        rates = train.groupby(name)["is_default"].mean() if train[name].nunique() <= 2 else None
        rate_text = (
            ""
            if rates is None
            else ", ".join(f"{value}: {rate:.2%}" for value, rate in rates.items())
        )
        sign_rows.append(
            f"| {name} | {rows['Coefficient'].iloc[0]:+.3f} | {'yes' if agrees else 'no'} | "
            f"{'no' if name in config.scorecard.excluded_features else 'yes'} | {rate_text} |"
        )

    scorecard = fit_scorecard(train, config.scorecard)
    raw = {
        name: scorecard.predict_proba(rows[used_features(scorecard)])[:, 1]
        for name, rows in [("train", train), ("validation", valid)]
    }
    calibration = fit_calibration(raw["validation"], y_valid)
    pd_valid = calibrate(raw["validation"], calibration)

    # The model's cut-off and the baseline's threshold, both chosen on validation.
    cutoff = best_cutoff(pd_valid, y_valid, limit)
    if cutoff is None:
        raise SystemExit(f"No cut-off keeps the validation default rate within {limit:.2%}.")
    amount_cut = best_cutoff(-valid["loan_amount"].to_numpy(), y_valid, limit, existing)
    guarantee_cut = best_cutoff(-valid["guarantee_share"].to_numpy(), y_valid, limit, existing)
    baseline = {"min_loan_amount": None if amount_cut is None else -amount_cut}

    kept = json.loads(paths.kept_categories.read_text(encoding="utf-8"))
    model = build_model(
        scorecard,
        calibration,
        kept,
        train,
        cutoff,
        limit,
        config.scorecard.model_version,
        config_path,
    )
    model["baseline"] = baseline
    save_model(model, paths.model_file)

    results = {
        "train": metrics(train["is_default"].to_numpy(), raw["train"]),
        "validation (raw)": metrics(y_valid, raw["validation"]),
        "validation (calibrated)": metrics(y_valid, pd_valid),
    }
    table = scorecard.table(style="detailed")
    table.to_csv(paths.scorecard_table, index=False)

    # Trade-off on validation: candidate cut-offs at PD quantiles, plus the chosen one.
    rows = []
    for q in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        c = float(np.quantile(pd_valid, q))
        rows.append({"cutoff": c} | summary(fast_track(pd_valid, c), y_valid))
    rows.append({"cutoff": cutoff} | summary(fast_track(pd_valid, cutoff), y_valid))
    tradeoff = pd.DataFrame(rows).sort_values("cutoff")
    tradeoff_rows = []
    for r in tradeoff.itertuples():
        label = f"**{r.cutoff:.2%} (chosen)**" if r.cutoff == cutoff else f"{r.cutoff:.2%}"
        tradeoff_rows.append(
            f"| {label} | {r.share:.1%} | {pct(r.default_rate)} | {r.share_of_defaults:.1%} |"
        )
    model_valid = summary(fast_track(pd_valid, cutoff), y_valid)
    base_valid = summary(
        fast_track(-valid["loan_amount"].to_numpy(), amount_cut, existing), y_valid
    )

    con = duckdb.connect()
    metric_rows = pd.DataFrame(
        [
            {"split": name} | {k: round(v, 4) for k, v in result.items()}
            for name, result in results.items()
        ]
    )
    con.register("metric_rows", metric_rows)
    con.register("variables", scorecard.binning_process_.summary())
    deciles = calibration_table(raw["validation"], y_valid).merge(
        calibration_table(pd_valid, y_valid), on=["decile", "loans"], suffixes=("_raw", "")
    )
    con.register("deciles", deciles)
    variables_table = md_table(
        con,
        """SELECT name AS feature, n_bins AS bins, round(iv, 4) AS iv, round(gini, 4) AS gini
           FROM variables ORDER BY iv DESC""",
    )
    deciles_table = md_table(
        con,
        """SELECT decile, loans, round(predicted_raw, 4) AS raw_pd,
                  round(predicted, 4) AS calibrated_pd, round(observed, 4) AS observed
           FROM deciles ORDER BY decile""",
    )
    amount_text = (
        "no threshold keeps within the limit"
        if amount_cut is None
        else f"loan amount above ${-amount_cut:,.0f}"
    )
    guarantee_text = (
        "no threshold keeps within the limit"
        if guarantee_cut is None
        else f"guarantee share above {-guarantee_cut:.0%}"
    )
    report = f"""# Scorecard: training and validation

{config.summary()}

The bins, points and coefficients are fitted on the training years. The calibration, the
model's cut-off and the baseline's threshold are chosen on the validation year. The test year
is not scored here: p1-evaluate scores it once, with everything below fixed.

## Ranking and calibration

| split | loans | defaults |
|---|---|---|
| train | {len(train):,} | {int(train["is_default"].sum()):,} |
| validation | {len(valid):,} | {int(y_valid.sum()):,} |

{md_table(con, "SELECT * FROM metric_rows")}

The raw scorecard PDs are too low on validation (mean {raw["validation"].mean():.2%} against an
observed {y_valid.mean():.2%}), so they are calibrated with Platt scaling fitted on validation:
calibrated log-odds = {calibration["slope"]:.4f} * raw log-odds {calibration["intercept"]:+.4f}.
A slope below 1 means the raw PDs were too spread out. Ranking, and so AUC, is unchanged.

Validation year, by PD decile:

{deciles_table}

## Cut-off

Risk limit: {limit:.2%}, the highest default rate accepted among fast-tracked loans
(configs/base.yaml, policy). The cut-off is the one with the largest fast-track share within
the limit. Fast track means PD below the cut-off.

| cut-off (PD below) | fast-track share | default rate among fast-tracked | share of all defaults |
|---|---|---|---|
{chr(10).join(tradeoff_rows)}

## Baseline rule

A rule a team could use without a model: fast-track businesses that have run for more than 2
years when the loan is large enough. Its threshold is chosen the same way as the cut-off.

- Chosen: {amount_text}. Validation fast-track share {base_valid["share"]:.1%}, default rate
  {pct(base_valid["default_rate"])}. The model: {model_valid["share"]:.1%} at
  {pct(model_valid["default_rate"])}.
- The rule first written in the problem statement used the SBA guarantee share instead:
  {guarantee_text}. Guarantee share does not rank risk in one direction: loans with a 75%
  guarantee default least and loans with 85% most.

## Feature sign check

A scorecard fitted with every feature, on the training years. More points must mean a bin with a
lower default rate, so each coefficient must have the sign that makes points follow the WoE.
Features where it does not are left out of the model (`excluded_features` in configs/base.yaml).
Training default rates are shown for the two-value features.

| feature | coefficient | points follow WoE | in the model | training default rate by value |
|---|---|---|---|---|
{chr(10).join(sign_rows)}

## Features by information value (training years)

{variables_table}

Bins, WoE and points for every feature: `results/scorecard_table.csv`.
Model file: `{paths.model_file.as_posix()}`, version {model["version"]}, config hash
{model["config_hash"]}. MLflow run `{run.info.run_id}`.
"""
    paths.scorecard_report.write_bytes(report.encode())

    mlflow.log_params(
        config.scorecard.model_dump()
        | {"min_category_count": config.features.min_category_count, "seed": config.seed}
        | {"train_years": str(config.split.train), "validation_years": str(config.split.validation)}
        | {
            "risk_limit": limit,
            "cutoff": cutoff,
            "baseline_min_loan_amount": baseline["min_loan_amount"],
        }
        | {f"calibration_{k}": v for k, v in calibration.items()}
    )
    mlflow.log_metrics(
        {
            f"{name.replace(' ', '_').replace('(', '').replace(')', '')}_{k}": v
            for name, result in results.items()
            for k, v in result.items()
        }
        | {
            "validation_fast_track_share": model_valid["share"],
            "validation_fast_track_default_rate": model_valid["default_rate"],
        }
    )
    for artifact in [
        config_path,
        paths.kept_categories,
        paths.scorecard_report,
        paths.scorecard_table,
        paths.model_file,
    ]:
        mlflow.log_artifact(str(artifact))

print(report)
