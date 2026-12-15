"""The only entry point for LLM calls in this repo.

Two factories return the same configured model for two frameworks:

    get_langchain_chat_model()   for LangChain and LangGraph
    get_pydantic_ai_model()      for Pydantic AI agents

Both switch on LLM_PROVIDER, and no model ID appears in code:

    bedrock     calls LLM_MODEL through the Bedrock Converse API, with the AWS_PROFILE session
    anthropic   calls ANTHROPIC_MODEL through the Claude API, with ANTHROPIC_API_KEY or an
                `ant auth login` sign-in

Temperature is 0 by default, which reduces variation between runs but does not guarantee
identical output. Newer Claude models reject the parameter altogether; for those it is left
out and a warning is logged.

``token_usage`` reads the token counts from either framework's response.
"""

from __future__ import annotations

import logging

import anthropic
from botocore.client import BaseClient
from botocore.config import Config
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrockConverse
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from pydantic import BaseModel, ConfigDict
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.bedrock import BedrockConverseModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.bedrock import BedrockProvider
from pydantic_ai.settings import ModelSettings

from shared.aws import boto3_session
from shared.config import LLMProvider, Settings, load_settings

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 300.0  # long structured outputs can take minutes
CONNECT_TIMEOUT_S = 5.0


class LLMConfigError(ValueError):
    """The environment does not say which model to call."""


def resolve_model(settings: Settings) -> tuple[LLMProvider, str]:
    """The configured provider and the model ID that belongs to it."""
    match settings.llm_provider:
        case LLMProvider.BEDROCK:
            name, model = "LLM_MODEL", settings.llm_model
        case LLMProvider.ANTHROPIC:
            name, model = "ANTHROPIC_MODEL", settings.anthropic_model
        case None:
            raise LLMConfigError("Set LLM_PROVIDER to bedrock or anthropic (see .env.example)")
    if model is None:
        raise LLMConfigError(f"LLM_PROVIDER={settings.llm_provider} needs {name} to be set")
    return settings.llm_provider, model


def supports_temperature(provider: LLMProvider, model: str) -> bool:
    """Whether the model accepts ``temperature``, according to Pydantic AI's model profiles."""
    source = BedrockProvider if provider is LLMProvider.BEDROCK else AnthropicProvider
    profile = source.model_profile(model) or {}
    return not profile.get("anthropic_disallows_sampling_settings", False)


def _usable_temperature(provider: LLMProvider, model: str, temperature: float) -> float | None:
    if supports_temperature(provider, model):
        return temperature
    logger.warning("%s does not accept temperature; calling it without one", model)
    return None


def _bedrock_client(settings: Settings, timeout_s: float) -> BaseClient:
    config = Config(
        connect_timeout=CONNECT_TIMEOUT_S,
        read_timeout=timeout_s,
        retries={"total_max_attempts": 3, "mode": "standard"},
    )
    return boto3_session(settings).client("bedrock-runtime", config=config)


def _api_key(settings: Settings) -> str | None:
    """None lets the SDK find an `ant auth login` sign-in."""
    key = settings.anthropic_api_key
    return key.get_secret_value() if key else None


def get_langchain_chat_model(
    settings: Settings | None = None,
    *,
    temperature: float = 0.0,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> BaseChatModel:
    """The configured model as a LangChain chat model."""
    settings = settings or load_settings()
    provider, model = resolve_model(settings)
    usable_temperature = _usable_temperature(provider, model, temperature)

    if provider is LLMProvider.BEDROCK:
        return ChatBedrockConverse(
            model=model,
            client=_bedrock_client(settings, timeout_s),
            bedrock_client=boto3_session(settings).client("bedrock"),
            temperature=usable_temperature,
            max_tokens=settings.llm_max_tokens,
        )
    key = _api_key(settings)
    return ChatAnthropic(
        model=model,
        client=anthropic.Anthropic(api_key=key, timeout=timeout_s),
        async_client=anthropic.AsyncAnthropic(api_key=key, timeout=timeout_s),
        temperature=usable_temperature,
        max_tokens=settings.llm_max_tokens,
    )


def get_pydantic_ai_model(
    settings: Settings | None = None,
    *,
    temperature: float = 0.0,
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> Model:
    """The configured model as a Pydantic AI model, for ``Agent(model, ...)``."""
    settings = settings or load_settings()
    provider, model = resolve_model(settings)
    model_settings = ModelSettings(max_tokens=settings.llm_max_tokens)
    usable_temperature = _usable_temperature(provider, model, temperature)
    if usable_temperature is not None:
        model_settings["temperature"] = usable_temperature

    if provider is LLMProvider.BEDROCK:
        bedrock = BedrockProvider(bedrock_client=_bedrock_client(settings, timeout_s))
        return BedrockConverseModel(model, provider=bedrock, settings=model_settings)
    client = anthropic.AsyncAnthropic(api_key=_api_key(settings), timeout=timeout_s)
    return AnthropicModel(
        model, provider=AnthropicProvider(anthropic_client=client), settings=model_settings
    )


class TokenUsage(BaseModel):
    """Token counts for cost logging.

    ``input_tokens`` is the full input, cached tokens included; the two cache fields say how
    much of it was read from or written to the cache, which is priced differently.
    """

    model_config = ConfigDict(frozen=True)

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


def token_usage(response: AIMessage | ModelResponse | AgentRunResult) -> TokenUsage:
    """Token counts of one LangChain message, Pydantic AI response or whole agent run."""
    if not isinstance(response, AIMessage):
        usage = response.usage
        return TokenUsage(
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=usage.cache_read_tokens,
            cache_write_tokens=usage.cache_write_tokens,
        )
    metadata = response.usage_metadata
    if metadata is None:  # logging zero would understate the cost
        raise ValueError("The message has no usage_metadata, so its cost cannot be logged")
    details = metadata.get("input_token_details", {})
    return TokenUsage(
        input_tokens=metadata["input_tokens"],
        output_tokens=metadata["output_tokens"],
        cache_read_tokens=details.get("cache_read") or 0,
        cache_write_tokens=details.get("cache_creation") or 0,
    )
