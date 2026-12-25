"""Load the raw SBA files into the interim parquet file and write the data manifest.

uv run task p1-load
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.data.load import load
from shared.config import load_typed_config

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)

raw_files = [config.paths.raw_dir / name for name in config.raw_data.files]
missing = [p.name for p in raw_files if not p.exists()]
if missing:
    raise SystemExit(f"Missing raw files: {missing}. Download them from data.sba.gov first.")

manifest = load(raw_files, config.raw_data.as_of, config.paths.interim_loans)
config.paths.data_manifest.parent.mkdir(parents=True, exist_ok=True)
config.paths.data_manifest.write_bytes(yaml.safe_dump(manifest, sort_keys=False).encode())
print(f"p1-load: {manifest['total_rows']:,} loans -> {config.paths.interim_loans}")
