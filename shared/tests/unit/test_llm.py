"""Unit tests for shared.llm. No network: models are built but never called."""

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import AIMessage
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.bedrock import BedrockConverseModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RequestUsage

from shared.config import Settings
from shared.llm import (
    LLMConfigError,
    TokenUsage,
    get_langchain_chat_model,
    get_pydantic_ai_model,
    token_usage,
)

TAKES_TEMPERATURE = "claude-sonnet-4-6"
REJECTS_TEMPERATURE = "claude-opus-5-5"


@pytest.fixture(autouse=True)
def fake_aws(monkeypatch):
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")


def settings_for(provider, model):
    if provider == "bedrock":
        return Settings(
            llm_provider=provider, llm_model=f"au.anthropic.{model}", aws_region="ap-southeast-2"
        )
    return Settings(llm_provider=provider, anthropic_model=model, anthropic_api_key="test-key")


@pytest.mark.parametrize(
    ("provider", "expected"), [("bedrock", ChatBedrockConverse), ("anthropic", ChatAnthropic)]
)
def test_langchain_factory_switches_on_provider(provider, expected):
    chat = get_langchain_chat_model(settings_for(provider, TAKES_TEMPERATURE))

    assert isinstance(chat, expected)
    assert chat.temperature == 0
    assert chat.max_tokens == 16000


@pytest.mark.parametrize(
    ("provider", "expected"), [("bedrock", BedrockConverseModel), ("anthropic", AnthropicModel)]
)
def test_pydantic_ai_factory_switches_on_provider(provider, expected):
    model = get_pydantic_ai_model(settings_for(provider, TAKES_TEMPERATURE))

    assert isinstance(model, expected)
    assert model.settings == {"temperature": 0, "max_tokens": 16000}


def test_bedrock_client_uses_region_and_timeout():
    settings = settings_for("bedrock", TAKES_TEMPERATURE)

    chat = get_langchain_chat_model(settings, timeout_s=42)

    assert chat.client.meta.region_name == "ap-southeast-2"
    assert chat.client.meta.config.read_timeout == 42


@pytest.mark.parametrize("provider", ["bedrock", "anthropic"])
def test_temperature_left_out_when_model_rejects_it(provider, caplog):
    settings = settings_for(provider, REJECTS_TEMPERATURE)

    assert get_langchain_chat_model(settings).temperature is None
    assert "temperature" not in get_pydantic_ai_model(settings).settings
    assert "does not accept temperature" in caplog.text


@pytest.mark.parametrize("factory", [get_langchain_chat_model, get_pydantic_ai_model])
@pytest.mark.parametrize(
    ("values", "missing"),
    [
        ({}, "LLM_PROVIDER"),
        ({"llm_provider": "bedrock", "anthropic_model": "m"}, "LLM_MODEL"),
        ({"llm_provider": "anthropic", "llm_model": "m"}, "ANTHROPIC_MODEL"),
    ],
)
def test_missing_configuration_names_the_variable(factory, values, missing, monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(LLMConfigError, match=missing):
        factory(Settings(**values))


def test_token_usage_is_the_same_for_both_frameworks():
    langchain = AIMessage(
        "ok",
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 20,
            "total_tokens": 120,
            "input_token_details": {"cache_read": 60, "cache_creation": 30},
        },
    )
    pydantic_ai = ModelResponse(
        parts=[],
        usage=RequestUsage(
            input_tokens=100, output_tokens=20, cache_read_tokens=60, cache_write_tokens=30
        ),
    )

    expected = TokenUsage(
        input_tokens=100, output_tokens=20, cache_read_tokens=60, cache_write_tokens=30
    )
    assert token_usage(langchain) == token_usage(pydantic_ai) == expected
    assert expected.total_tokens == 120


def test_token_usage_of_an_agent_run():
    run = Agent(TestModel()).run_sync("hi")

    usage = token_usage(run)

    assert usage.input_tokens > 0
    assert usage.output_tokens > 0


def test_token_usage_refuses_a_message_without_counts():
    with pytest.raises(ValueError, match="usage_metadata"):
        token_usage(AIMessage("ok"))
