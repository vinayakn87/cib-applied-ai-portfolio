from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from shared.config import (
    LLMProvider,
    Settings,
    deep_merge,
    load_config,
    load_settings,
    load_typed_config,
    read_yaml,
)


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_deep_merge_merges_nested_and_replaces_lists():
    base = {"model": {"lr": 0.1, "depth": 4}, "features": ["a", "b"], "seed": 1}
    override = {"model": {"lr": 0.05}, "features": ["c"]}

    merged = deep_merge(base, override)

    assert merged == {"model": {"lr": 0.05, "depth": 4}, "features": ["c"], "seed": 1}


def test_deep_merge_does_not_mutate_inputs():
    base = {"model": {"lr": 0.1}}
    override = {"model": {"lr": 0.05}}

    deep_merge(base, override)

    assert base == {"model": {"lr": 0.1}}
    assert override == {"model": {"lr": 0.05}}


def test_deep_merge_scalar_can_replace_mapping():
    assert deep_merge({"a": {"b": 1}}, {"a": None}) == {"a": None}


def test_load_config_applies_overrides_in_order(tmp_path):
    base = write(tmp_path / "base.yaml", "seed: 42\nmodel:\n  lr: 0.1\n  depth: 4\n")
    first = write(tmp_path / "first.yaml", "model:\n  lr: 0.05\n")
    second = write(tmp_path / "second.yaml", "model:\n  lr: 0.01\n")

    assert load_config(base, first, second) == {"seed": 42, "model": {"lr": 0.01, "depth": 4}}


def test_read_yaml_empty_file_is_empty_dict(tmp_path):
    assert read_yaml(write(tmp_path / "empty.yaml", "")) == {}


def test_read_yaml_rejects_non_mapping(tmp_path):
    with pytest.raises(ValueError, match="must contain a mapping"):
        read_yaml(write(tmp_path / "list.yaml", "- a\n- b\n"))


def test_load_config_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.yaml")


class ModelCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lr: float
    depth: int


class ExperimentCfg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int
    model: ModelCfg


def test_load_typed_config_validates(tmp_path):
    base = write(tmp_path / "base.yaml", "seed: 42\nmodel:\n  lr: 0.1\n  depth: 4\n")

    cfg = load_typed_config(ExperimentCfg, base)

    assert cfg.model.depth == 4


def test_load_typed_config_rejects_typo_in_override(tmp_path):
    base = write(tmp_path / "base.yaml", "seed: 42\nmodel:\n  lr: 0.1\n  depth: 4\n")
    typo = write(tmp_path / "typo.yaml", "model:\n  learning_rate: 0.05\n")

    with pytest.raises(ValidationError):
        load_typed_config(ExperimentCfg, base, typo)


@pytest.fixture
def clean_env(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_settings_come_from_dotenv_above_the_working_directory(tmp_path, monkeypatch, clean_env):
    (tmp_path / ".env").write_text("LLM_PROVIDER=bedrock\nLLM_MODEL=from-file\nAWS_PROFILE=\n")
    project = tmp_path / "p1"
    project.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.setenv("LLM_MODEL", "from-environment")

    settings = load_settings()

    assert settings.llm_provider is LLMProvider.BEDROCK
    assert settings.llm_model == "from-environment"
    assert settings.aws_profile is None  # blank counts as unset


def test_blank_environment_variable_does_not_hide_dotenv(tmp_path, monkeypatch, clean_env):
    (tmp_path / ".env").write_text("S3_BUCKET=from-file\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("S3_BUCKET", "")

    assert load_settings().s3_bucket == "from-file"


def test_settings_reject_unknown_provider_and_hide_the_key(clean_env):
    with pytest.raises(ValidationError):
        Settings(llm_provider="openai")
    assert "secret" not in repr(Settings(anthropic_api_key="secret"))


def test_env_example_lists_settings_with_blank_values():
    path = Path(__file__).parents[3] / ".env.example"
    lines = [x for x in path.read_text().splitlines() if x and not x.startswith("#")]

    assert all(line.endswith("=") for line in lines)
    assert {line.rstrip("=").lower() for line in lines} == set(Settings.model_fields) - {
        "llm_max_tokens"
    }
