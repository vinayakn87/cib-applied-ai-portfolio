"""Train the default model on the training years (placeholder).

uv run task p1-train
"""

from __future__ import annotations

import argparse
from pathlib import Path

from p1_credit_ml.config import DEFAULT_CONFIG, P1Config
from shared.config import load_typed_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()

    config = load_typed_config(P1Config, args.config)
    print(f"p1-train: not built yet. Config OK: {config.summary()}")


if __name__ == "__main__":
    main()
