"""PSI of every feature and of the score: training years against each later year.

uv run task p1-monitor   (after p1-scorecard)

Writes results/psi_report.md. Thresholds come from configs/base.yaml (monitoring): above
psi_watch is watched, above psi_review triggers a review.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.features.build import FEATURES, RAW_COLUMNS, add_features, apply_kept_categories
from p1_credit_ml.monitoring.psi import bin_shares, psi, status
from p1_credit_ml.scoring import load_model, score_applications
from shared.config import load_typed_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)
paths, watch, review = config.paths, config.monitoring.psi_watch, config.monitoring.psi_review

model = load_model(paths.model_file)
loans = duckdb.sql(
    f"SELECT {', '.join(RAW_COLUMNS)}, split FROM '{paths.target_loans.as_posix()}' "
    "WHERE split IS NOT NULL"
).df()

columns = {}
for name in ["train", "validation", "test"]:
    raw = loans[loans["split"] == name].reset_index(drop=True)
    frame = apply_kept_categories(add_features(raw), model["kept_categories"])
    frame["score (PD)"] = score_applications(raw, model, with_reasons=False)["pd"].to_numpy()
    columns[name] = frame

years = {"validation": str(config.split.validation), "test": str(config.split.test)}
rows = []
for column in ["score (PD)", *FEATURES]:
    row = {"feature": column}
    for name, label in years.items():
        value = psi(*bin_shares(columns["train"][column], columns[name][column]))
        row[label] = value
        row[f"{label} status"] = status(value, watch, review)
    rows.append(row)
table = pd.DataFrame(rows)

lines = [
    f"| {r['feature']} | "
    + " | ".join(f"{r[label]:.3f} ({r[f'{label} status']})" for label in years.values())
    + " |"
    for r in rows
]
flagged = table[(table[[f"{label} status" for label in years.values()]] == "review").any(axis=1)]
flagged_text = ", ".join(flagged["feature"]) if len(flagged) else "none"

# For each flagged feature, the categories whose share moved most between training and test.
shifts = []
for column in flagged["feature"]:
    train_share = columns["train"][column].value_counts(normalize=True)
    test_share = columns["test"][column].value_counts(normalize=True)
    moved = pd.concat([train_share, test_share], axis=1, keys=["train", "test"]).fillna(0)
    moved = moved.loc[(moved["test"] - moved["train"]).abs().sort_values(ascending=False).index[:4]]
    shifts.append(f"**{column}** ({config.split.train} against {config.split.test}):")
    shifts += [f"- {value}: {r.train:.1%} to {r.test:.1%}" for value, r in moved.iterrows()]
    shifts.append("")

report = f"""# Stability: training years against later years

{config.summary()}

Population stability index (PSI) of the score and of each feature, with the training years
({config.split.train}) as the expected mix. Numeric values are cut at the training deciles;
categories and flags use their own values. Thresholds (configs/base.yaml): above {watch} is
watched, above {review} triggers a review.

| feature | {" | ".join(years.values())} |
|---|{"---|" * len(years)}
{chr(10).join(lines)}

Above the review threshold in either year: {flagged_text}.

{chr(10).join(shifts)}
## What triggers a retraining review

These are the rules a model owner would apply each quarter to newly approved loans. The data
here has one validation and one test year, so they are applied to those years above.

1. **Score PSI above {review}**: the mix of applicants has moved enough that the cut-off, a PD
   value, fast-tracks a different share than planned. Review the fast-track share and the
   cut-off.
2. **Feature PSI above {review}**: find out why (a new SBA program, a change in how a field is
   recorded, or a real change in applicants) before trusting the score for that group.
3. **Fast-track default rate above the risk limit**, once loans have run long enough to show
   defaults: the hard trigger. Retrain or recalibrate on recent years, and lower the cut-off
   until then.

PSI shows that the inputs moved, not that the model got worse. A breach of rule 3 is what
shows the model failing its purpose, and it arrives late, because defaults take up to
{config.target.window_months} months to appear. Rules 1 and 2 are the early warning.
"""
paths.psi_report.write_bytes(report.encode())
print(report)
