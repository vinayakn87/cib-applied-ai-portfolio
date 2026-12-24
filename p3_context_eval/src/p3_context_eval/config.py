"""Settings for p3, read from configs/*.yaml."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

DEFAULT_CONFIG = Path("p3_context_eval/configs/base.yaml")


class SemanticLayerPaths(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cards_dir: Path
    tables_file: Path
    view_target: Path  # the DuckDB view built from the model: not part of the model
    generated_dir: Path


class SplitConfig(BaseModel):
    """How many questions of each group go to tuning. The rest are reported."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    seed: int
    tuning: dict[str, int]  # group name: answerable by first metric, the others by type


class P3Config(BaseModel):
    """Paths are relative to the repository root."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    bank_db: Path
    reference_date: date
    ask_log: Path
    questions_file: Path
    golden_dir: Path
    results_dir: Path
    split: SplitConfig
    semantic_layer: SemanticLayerPaths
