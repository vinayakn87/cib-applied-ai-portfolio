"""Environment settings (``Settings``) and layered YAML configuration (``load_config``).

``Settings`` holds what differs per machine: AWS profile, LLM provider, credentials. It is
read from real environment variables first, then the nearest ``.env``.

YAML holds what defines an experiment: a base config plus zero or more override files, for
example ``configs/base.yaml`` then ``configs/experiments/lgbm_tuned.yaml``. Overrides are
deep-merged in order: nested mappings merge key by key, every other value (including lists) is
replaced. Callers validate the merged result against their own Pydantic model so typos fail
loudly.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from dotenv import find_dotenv
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(StrEnum):
    BEDROCK = "bedrock"
    ANTHROPIC = "anthropic"


class Settings(BaseSettings):
    """Machine-specific settings. Field names are the environment variable names, lowercased.

    Every field is optional, because no single task needs all of them: whoever uses a value
    checks that it is there. Blank counts as unset, so an unfilled line in ``.env`` cannot
    shadow an AWS profile or an Anthropic sign-in.
    """

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore", frozen=True)

    aws_profile: str | None = None
    aws_region: str | None = None  # None: use the region in the AWS profile

    llm_provider: LLMProvider | None = None
    llm_model: str | None = None  # Bedrock model or inference profile ID
    llm_max_tokens: int = Field(default=16000, gt=0)

    anthropic_model: str | None = None  # Claude API model ID
    anthropic_api_key: SecretStr | None = None

    sagemaker_role_arn: str | None = None
    s3_bucket: str | None = None


def load_settings() -> Settings:
    """Read the environment, then the nearest ``.env`` at or above the working directory."""
    return Settings(_env_file=find_dotenv(usecwd=True) or None)  # type: ignore[call-arg]


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Return a new dict with ``override`` merged into ``base``. Inputs are not mutated."""
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def read_yaml(path: Path) -> dict[str, Any]:
    """Read one YAML file that must contain a mapping (an empty file gives ``{}``)."""
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"Config file {path} must contain a mapping, got {type(data).__name__}")
    return data


def load_config(base_path: Path, *override_paths: Path) -> dict[str, Any]:
    """Load ``base_path`` and deep-merge each override file on top, in order."""
    config = read_yaml(base_path)
    for path in override_paths:
        config = deep_merge(config, read_yaml(path))
    return config


def load_typed_config[T: BaseModel](model: type[T], base_path: Path, *override_paths: Path) -> T:
    """Load and merge configs, then validate them into ``model``."""
    return model.model_validate(load_config(base_path, *override_paths))
