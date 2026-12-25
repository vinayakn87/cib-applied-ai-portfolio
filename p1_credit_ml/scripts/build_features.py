"""Build the model features for the train, validation and test years, grouping rare categories.

uv run task p1-features   (after p1-target)

Writes data/processed/features.parquet and data/processed/kept_categories.json. The kept
categories are counted on the training years only; scoring a new loan uses the same file.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.features.build import (
    GROUPED,
    OTHER,
    RAW_COLUMNS,
    add_features,
    apply_kept_categories,
    fit_kept_categories,
)
from shared.config import load_typed_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)
paths = config.paths

if not paths.target_loans.exists():
    raise SystemExit("No labelled loans yet: run `uv run task p1-target` first.")

loans = duckdb.sql(
    f"SELECT {', '.join(RAW_COLUMNS)}, ApprovalFY, is_default, split "
    f"FROM '{paths.target_loans.as_posix()}' WHERE split IS NOT NULL"
).df()

features = add_features(loans)
features[["ApprovalFY", "is_default", "split"]] = loans[["ApprovalFY", "is_default", "split"]]
kept = fit_kept_categories(features, config.features.min_category_count)
features = apply_kept_categories(features, kept)

paths.features.parent.mkdir(parents=True, exist_ok=True)
features.to_parquet(paths.features, index=False)
paths.kept_categories.write_bytes((json.dumps(kept, indent=2) + "\n").encode())

print(f"Wrote {paths.features} ({len(features):,} loans) and {paths.kept_categories}")
print(f"Kept categories (at least {config.features.min_category_count} training loans):")
for column in GROUPED:
    print(f"  {column}: {len(kept[column])} kept")
print(f'Share of loans in "{OTHER}" by split:')
print((features[[*GROUPED, "business_age"]] == OTHER).groupby(features["split"]).mean().round(4))
