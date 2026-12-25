"""Settings for p1, read from configs/*.yaml."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_CONFIG = Path("p1_credit_ml/configs/base.yaml")


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Paths(Frozen):
    raw_dir: Path
    interim_dir: Path
    processed_dir: Path
    results_dir: Path
    interim_loans: Path
    data_manifest: Path
    data_profile: Path
    column_classification: Path
    target_loans: Path
    bad_rate_table: Path
    bad_rate_chart: Path
    features: Path
    kept_categories: Path
    scorecard_report: Path
    scorecard_table: Path
    model_file: Path
    evaluation_report: Path
    fast_track_chart: Path
    reason_examples: Path
    importance_chart: Path
    example_applications: Path
    psi_report: Path
    mlruns_dir: Path


class RawData(Frozen):
    """The SBA files to load, by name within raw_dir, and the snapshot date they share."""

    as_of: date
    files: tuple[str, ...] = Field(min_length=1)
    dictionary: str


class Target(Frozen):
    window_months: int = Field(gt=0)


class Features(Frozen):
    min_category_count: int = Field(gt=0)


class ScorecardSettings(Frozen):
    min_bin_size: float = Field(gt=0, le=0.5)
    max_n_bins: int = Field(ge=2)
    scorecard_points: float
    odds: float = Field(gt=0)
    pdo: float = Field(gt=0)
    excluded_features: tuple[str, ...] = ()
    model_version: str


class Policy(Frozen):
    """The triage policy: set by the business and fixed before the test year is scored."""

    risk_limit: float = Field(gt=0, lt=1)
    approved_by: str
    approved_on: date
    sensitivity_limits: tuple[float, ...]
    bootstrap_samples: int = Field(ge=100)


class Monitoring(Frozen):
    psi_watch: float = Field(gt=0)
    psi_review: float = Field(gt=0)

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.psi_watch >= self.psi_review:
            raise ValueError("psi_watch must be below psi_review")
        return self


class Years(Frozen):
    """Approval fiscal years, both ends included."""

    first: int
    last: int

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.first > self.last:
            raise ValueError(f"first year {self.first} is after last year {self.last}")
        return self

    def __str__(self) -> str:
        return f"FY{self.first}" if self.first == self.last else f"FY{self.first}-FY{self.last}"


class Split(Frozen):
    train: Years
    validation: Years
    test: Years

    @model_validator(mode="after")
    def _out_of_time(self) -> Self:
        if not self.train.last < self.validation.first <= self.validation.last < self.test.first:
            raise ValueError("train, validation and test years must be in order and not overlap")
        return self


class P1Config(Frozen):
    """Paths are relative to the repository root."""

    seed: int
    paths: Paths
    raw_data: RawData
    target: Target
    split: Split
    features: Features
    scorecard: ScorecardSettings
    policy: Policy
    monitoring: Monitoring

    def summary(self) -> str:
        return (
            f"seed {self.seed}; default = charged off within {self.target.window_months} months; "
            f"train {self.split.train}, validation {self.split.validation}, "
            f"test {self.split.test}"
        )
