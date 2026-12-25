"""Write results/data_profile.md from the interim parquet file and the data manifest.

uv run task p1-profile   (after p1-load)
"""

from __future__ import annotations

import argparse
from pathlib import Path

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from p1_credit_ml.data.profile import profile
from shared.config import load_typed_config, read_yaml

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
config = load_typed_config(P1Config, parser.parse_args().config)

if not config.paths.interim_loans.exists():
    raise SystemExit("No interim data yet: run `uv run task p1-load` first.")
text = profile(config.paths.interim_loans, read_yaml(config.paths.data_manifest), config)
config.paths.data_profile.write_bytes(text.encode())
print(f"p1-profile: -> {config.paths.data_profile}")
