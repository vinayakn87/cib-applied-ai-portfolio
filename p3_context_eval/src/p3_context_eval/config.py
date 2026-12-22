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
    generated_dir: Path


class P3Config(BaseModel):
    """Paths are relative to the repository root."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    bank_db: Path
    reference_date: date
    ask_log: Path
    questions_file: Path
    semantic_layer: SemanticLayerPaths
