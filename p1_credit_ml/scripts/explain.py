"""Reasons for five validation loans, the feature importance chart, and API example requests.

uv run task p1-explain   (after p1-scorecard)

Writes results/reason_examples.md, results/feature_importance.png and
examples/applications.json. The five loans are picked at fixed PD percentiles of the
validation year, so the examples span both bands and do not depend on chance.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.features.build import RAW_COLUMNS
from p1_credit_ml.scoring import load_model, score_applications
from shared.config import load_typed_config

sys.stdout.reconfigure(
    encoding="utf-8"
)  # reports use arrows; Windows consoles may default to cp1252

PERCENTILES = [0.05, 0.30, 0.55, 0.80, 0.98]
LABELS = {
    "loan_amount": "Loan amount",
    "processing_method": "SBA processing method",
    "guarantee_share": "SBA guarantee share",
    "has_collateral": "Collateral",
    "naics_sector": "Industry (NAICS sector)",
    "jobs_supported": "Jobs supported",
    "business_age": "Business age",
    "is_revolver": "Revolving line or term loan",
    "business_type": "Business type",
    "is_franchise": "Franchise",
}
BLUE, INK, MUTED = "#257de0", "#191919", "#666666"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)
paths = config.paths

model = load_model(paths.model_file)
valid = duckdb.sql(
    f"SELECT {', '.join(RAW_COLUMNS)}, is_default FROM '{paths.target_loans.as_posix()}' "
    "WHERE split = 'validation'"
).df()
scored = score_applications(valid, model, with_reasons=False)
order = scored["pd"].sort_values(kind="stable").index
picked = [order[int(p * (len(order) - 1))] for p in PERCENTILES]
examples = valid.loc[picked]
explained = score_applications(examples, model)


def application(row: pd.Series, number: int) -> dict:
    """The API request body for one raw loan."""

    def clean(value: object) -> object:
        return None if value is None or pd.isna(value) else value

    return {
        "application_id": f"example-{number}",
        "loan_amount": float(row["GrossApproval"]),
        "sba_guaranteed_amount": float(row["SBAGuaranteedApproval"]),
        "jobs_supported": int(row["JobsSupported"]),
        "naics_code": clean(row["NaicsCode"]),
        "processing_method": clean(row["ProcessingMethod"]),
        "business_type": clean(row["BusinessType"]),
        "business_age": clean(row["BusinessAge"]),
        "franchise_code": clean(row["FranchiseCode"]),
        "is_revolver": bool(row["RevolverStatus"]),
        "has_collateral": bool(row["CollateralInd"]),
    }


requests = [application(examples.loc[i], n) for n, i in enumerate(picked, start=1)]
paths.example_applications.parent.mkdir(parents=True, exist_ok=True)
paths.example_applications.write_bytes((json.dumps(requests, indent=2) + "\n").encode())

sections = []
for n, (i, request) in enumerate(zip(picked, requests, strict=True), start=1):
    result = explained.loc[i]
    fields = "\n".join(f"  {k}: {v}" for k, v in request.items() if k != "application_id")
    reasons = "\n".join(
        f"  {r['text']}  ({r['points_vs_average']:+.1f} points)" for r in result["reasons"]
    )
    outcome = "yes" if examples.loc[i, "is_default"] == 1 else "no"
    sections.append(
        f"""## Example {n}: PD percentile {PERCENTILES[n - 1]:.0%} of {config.split.validation}

```
Application example-{n}                      Model v{model["version"]}
Probability of default within {config.target.window_months} months:   {result["pd"]:.2%}
Band:   {result["band"]}         (cut-off: PD below {model["cutoff"]:.2%})
Score:  {result["score"]:.0f} points

Main reasons for the score
{reasons}

Application
{fields}
```

Charged off within {config.target.window_months} months: {outcome}.
"""
    )

report = f"""# Reasons for the score: five validation loans

Each reason is a feature whose points for this loan differ most from the average points that
feature gave training loans. Fewer points than average raise the PD (↑), more points lower it
(↓). The text comes from fixed templates (`src/p1_credit_ml/models/reasons.py`); no LLM is
involved. The reasons show what moved the score, not what causes default.

The loans are picked at fixed PD percentiles of the validation year. The same five
applications are in `examples/applications.json`, to send to the API.

{chr(10).join(sections)}"""
paths.reason_examples.write_bytes(report.encode())

# Global importance: information value of each feature on the training years.
iv = model["scorecard"].binning_process_.summary().set_index("name")["iv"].sort_values()
fig, ax = plt.subplots(figsize=(7, 4.2), dpi=150)
ax.barh([LABELS[n] for n in iv.index], iv.to_numpy(), color=BLUE, height=0.6)
for y, value in enumerate(iv.to_numpy()):
    ax.text(value + 0.008, y, f"{value:.3f}", va="center", fontsize=8, color=MUTED)
ax.set_xlim(0, float(np.max(iv)) * 1.15)
ax.set_xlabel("Information value on the training years", color=MUTED)
ax.set_title(
    "Which features separate defaults from repaid loans", color=INK, loc="left", fontsize=11
)
for side in ["top", "right"]:
    ax.spines[side].set_visible(False)
for side in ["left", "bottom"]:
    ax.spines[side].set_color("#cccccc")
ax.tick_params(colors=MUTED)
fig.tight_layout()
fig.savefig(paths.importance_chart)

print(report)
print(f"Wrote {paths.reason_examples}, {paths.importance_chart} and {paths.example_applications}")
