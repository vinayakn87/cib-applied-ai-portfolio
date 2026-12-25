"""Fit the points scorecard on the training years and score the validation year.

uv run task p1-scorecard   (after p1-features)

Writes results/scorecard.md and results/scorecard_table.csv, and logs the run to the local
MLflow store. The test year is not scored here: it is scored once, at evaluation.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import mlflow
import pandas as pd

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.data.profile import md_table
from p1_credit_ml.features.build import FEATURES
from p1_credit_ml.models.scorecard import fit_scorecard, metrics
from p1_credit_ml.tracking import start_tracking
from shared.config import load_typed_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config_path = parser.parse_args().config
config = load_typed_config(P1Config, config_path)
paths = config.paths

if not paths.features.exists():
    raise SystemExit("No features yet: run `uv run task p1-features` first.")
features = pd.read_parquet(paths.features)
scored = {name: features[features["split"] == name] for name in ["train", "validation"]}

start_tracking(paths.mlruns_dir)
with mlflow.start_run(run_name="scorecard") as run:
    scorecard = fit_scorecard(scored["train"], config.scorecard)
    results = {
        name: metrics(rows["is_default"].to_numpy(), scorecard.predict_proba(rows[FEATURES])[:, 1])
        for name, rows in scored.items()
    }

    table = scorecard.table(style="detailed")
    table.to_csv(paths.scorecard_table, index=False)

    con = duckdb.connect()
    metric_rows = pd.DataFrame(
        [
            {"split": name, "loans": len(rows), "defaults": int(rows["is_default"].sum())}
            | {k: round(v, 4) for k, v in results[name].items()}
            for name, rows in scored.items()
        ]
    )
    con.register("metric_rows", metric_rows)
    con.register("variables", scorecard.binning_process_.summary())
    variables_table = md_table(
        con,
        """SELECT name AS feature, n_bins AS bins, round(iv, 4) AS iv, round(gini, 4) AS gini,
            selected FROM variables ORDER BY iv DESC""",
    )
    report = f"""# Scorecard (optbinning)

{config.summary()}

Binning and coefficients are fitted on the training years only. The test year is not scored
here; it is scored once, at evaluation.

## Ranking and calibration

{md_table(con, "SELECT * FROM metric_rows")}

## Features by information value (training years)

{variables_table}

Bins, WoE and points for every feature: `results/scorecard_table.csv`.
MLflow run `{run.info.run_id}`.
"""
    paths.scorecard_report.write_bytes(report.encode())

    mlflow.log_params(
        config.scorecard.model_dump()
        | {"min_category_count": config.features.min_category_count, "seed": config.seed}
        | {"train_years": str(config.split.train), "validation_years": str(config.split.validation)}
    )
    mlflow.log_metrics(
        {f"{name}_{k}": v for name, result in results.items() for k, v in result.items()}
    )
    artifacts = [config_path, paths.kept_categories, paths.scorecard_report, paths.scorecard_table]
    for artifact in artifacts:
        mlflow.log_artifact(str(artifact))

print(report)
