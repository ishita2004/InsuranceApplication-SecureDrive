"""LLM access for the AI agents (skill.md §13).

Agents are rules-first. When AI_PROVIDER is `anthropic` (Claude API) or `foundry` (Claude on Microsoft Foundry), an
agent may ask Claude for a structured answer; anything other than a schema-valid, non-refused answer makes the agent
fall back to its rules engine.

Foundry settings (read from the environment, names defined by the Anthropic SDK):
  ANTHROPIC_FOUNDRY_RESOURCE  resource name -> https://<resource>.services.ai.azure.com/anthropic/
  ANTHROPIC_FOUNDRY_BASE_URL  alternative to the resource name (full endpoint URL)
  ANTHROPIC_FOUNDRY_API_KEY   API key; when unset, Microsoft Entra ID is used via DefaultAzureCredential
                              (Managed Identity in Azure, `az login` locally), scope https://ai.azure.com/.default
  AI_MODEL                    the Foundry *deployment name* (defaults to the model id, e.g. claude-opus-5-5)
  AI_PRICING_MODEL            model id for cost accounting when the deployment name is custom

Azure OpenAI in Foundry (AI_PROVIDER=azure_openai, OpenAI SDK, e.g. a gpt-5-nano deployment):
  AZURE_OPENAI_ENDPOINT       https://<resource>.cognitiveservices.azure.com/ (or .openai.azure.com)
  AZURE_OPENAI_API_KEY        key; when unset, Entra ID (scope https://cognitiveservices.azure.com/.default)
  AZURE_OPENAI_API_VERSION    default 2025-04-01-preview
  AZURE_OPENAI_REASONING_EFFORT  minimal|low|medium|high for reasoning models (default low); empty = not sent
  AI_MODEL                    the deployment name (e.g. gpt-5-nano)
"""

import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, Protocol, TypeVar

from pydantic import BaseModel

from insurance_shared.config import ConfigurationError

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-opus-5-5"
PROVIDERS = frozenset({"rules", "anthropic", "foundry", "azure_openai"})
AZURE_OPENAI_ENTRA_SCOPE = "https://cognitiveservices.azure.com/.default"
AZURE_OPENAI_API_VERSION = "2025-04-01-preview"
FOUNDRY_ENTRA_SCOPE = "https://ai.azure.com/.default"

# USD per 1M tokens (input, output). Keep in sync with provider pricing when changing AI_MODEL.
PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "gpt-5-nano": (0.05, 0.40),  # Azure OpenAI Global Standard list price; check your Azure price sheet
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "rules": (0.0, 0.0),
}

T = TypeVar("T", bound=BaseModel)


@dataclass
class LLMUsage:
    input_tokens: int = 0
    output_tokens: int = 0

    def cost_usd(self, model: str) -> float:
        price_in, price_out = PRICING_PER_MTOK.get(model, (0.0, 0.0))
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000


@dataclass
class LLMResult(Generic[T]):
    output: T | None
    model: str
    usage: LLMUsage = field(default_factory=LLMUsage)
    latency_ms: float = 0.0
    refused: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.output is not None and not self.refused and self.error is None


class LLMClient(Protocol):
    model: str

    def structured(self, system: str, user: str, schema: type[T]) -> LLMResult[T]: ...


class CredentialError(RuntimeError):
    """Raised when a credential (e.g. an Entra ID token) cannot be obtained; treated like an API error."""


class AnthropicLLMClient:
    """Claude via the official SDK with Pydantic structured outputs.

    `client` may be any Anthropic SDK client exposing `messages.parse` (Anthropic, AnthropicFoundry, ...).
    `model` is what the API receives (on Foundry: the deployment name); `pricing_model` is used for cost accounting.
    """

    def __init__(self, model: str = DEFAULT_MODEL, max_tokens: int = 2048, timeout: float = 30.0,
                 client: Any = None, pricing_model: str | None = None, provider: str = "anthropic") -> None:
        import anthropic  # imported lazily: the SDK is only needed when an LLM provider is configured

        self.model = pricing_model or model
        self.deployment = model
        self.provider = provider
        self.max_tokens = max_tokens
        self._client = client or anthropic.Anthropic(timeout=timeout, max_retries=2)

    def structured(self, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        import anthropic

        started = time.perf_counter()
        try:
            response = self._client.messages.parse(
                model=self.deployment,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
        except (anthropic.APIError, CredentialError) as exc:
            logger.warning("ai.llm_error", extra={"model": self.model, "provider": self.provider,
                                                  "error_type": type(exc).__name__})
            return LLMResult(None, self.model, error=type(exc).__name__,
                             latency_ms=(time.perf_counter() - started) * 1000)
        usage = LLMUsage(response.usage.input_tokens, response.usage.output_tokens)
        latency = (time.perf_counter() - started) * 1000
        if response.stop_reason == "refusal":
            return LLMResult(None, self.model, usage, latency, refused=True)
        return LLMResult(response.parsed_output, self.model, usage, latency)


class AzureOpenAILLMClient:
    """GPT models deployed in Microsoft Foundry / Azure OpenAI, via the OpenAI SDK's structured outputs."""

    def __init__(self, deployment: str, client: Any, pricing_model: str | None = None,
                 max_completion_tokens: int = 4096, reasoning_effort: str | None = "low") -> None:
        self.model = pricing_model or deployment
        self.deployment = deployment
        self.provider = "azure_openai"
        self._client = client
        self.max_completion_tokens = max_completion_tokens
        self.reasoning_effort = reasoning_effort or None

    def structured(self, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        import openai

        started = time.perf_counter()
        extra: dict[str, Any] = {"reasoning_effort": self.reasoning_effort} if self.reasoning_effort else {}
        try:
            completion = self._client.chat.completions.parse(
                model=self.deployment,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format=schema,
                max_completion_tokens=self.max_completion_tokens,
                **extra,
            )
        except (openai.OpenAIError, CredentialError) as exc:  # API errors, truncation, content filter, auth
            logger.warning("ai.llm_error", extra={"model": self.model, "provider": self.provider,
                                                  "error_type": type(exc).__name__})
            return LLMResult(None, self.model, error=type(exc).__name__,
                             latency_ms=(time.perf_counter() - started) * 1000)
        latency = (time.perf_counter() - started) * 1000
        tokens = completion.usage
        usage = LLMUsage(tokens.prompt_tokens, tokens.completion_tokens) if tokens else LLMUsage()
        message = completion.choices[0].message
        if message.refusal:
            return LLMResult(None, self.model, usage, latency, refused=True)
        if message.parsed is None:
            return LLMResult(None, self.model, usage, latency, error="EmptyParsedOutput")
        return LLMResult(message.parsed, self.model, usage, latency)


def build_azure_openai_client(timeout: float = 30.0) -> Any:
    """AzureOpenAI from AZURE_OPENAI_* variables; API key when set, otherwise Microsoft Entra ID."""
    endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    if not endpoint or not endpoint.startswith("https://"):
        raise ConfigurationError("AI_PROVIDER=azure_openai needs AZURE_OPENAI_ENDPOINT (https://…)")
    from openai import AzureOpenAI

    version = os.environ.get("AZURE_OPENAI_API_VERSION") or AZURE_OPENAI_API_VERSION
    api_key = os.environ.get("AZURE_OPENAI_API_KEY")
    if api_key:
        return AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version=version, timeout=timeout,
                           max_retries=2)
    return AzureOpenAI(azure_endpoint=endpoint, azure_ad_token_provider=_entra_token_provider(AZURE_OPENAI_ENTRA_SCOPE),
                       api_version=version, timeout=timeout, max_retries=2)


def _entra_token_provider(scope: str = FOUNDRY_ENTRA_SCOPE) -> Callable[[], str]:
    try:
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
    except ImportError as exc:
        raise ConfigurationError(
            "Entra ID authentication (no API key set) needs the azure-identity package"
        ) from exc
    inner = get_bearer_token_provider(DefaultAzureCredential(), scope)

    def provider() -> str:
        try:
            return inner()
        except Exception as exc:  # any azure-identity failure: no managed identity, not logged in, …
            raise CredentialError(f"Entra ID token unavailable: {type(exc).__name__}") from exc

    return provider


def build_foundry_client(timeout: float = 30.0) -> Any:
    """AnthropicFoundry from ANTHROPIC_FOUNDRY_* variables; API key when set, otherwise Microsoft Entra ID."""
    resource = os.environ.get("ANTHROPIC_FOUNDRY_RESOURCE")
    base_url = os.environ.get("ANTHROPIC_FOUNDRY_BASE_URL")
    if not (resource or base_url):
        raise ConfigurationError("AI_PROVIDER=foundry needs ANTHROPIC_FOUNDRY_RESOURCE or ANTHROPIC_FOUNDRY_BASE_URL")
    if resource and base_url:
        raise ConfigurationError("Set only one of ANTHROPIC_FOUNDRY_RESOURCE and ANTHROPIC_FOUNDRY_BASE_URL")
    location: dict[str, str] = {"resource": resource} if resource else {"base_url": base_url or ""}
    from anthropic import AnthropicFoundry

    api_key = os.environ.get("ANTHROPIC_FOUNDRY_API_KEY")
    if api_key:
        return AnthropicFoundry(api_key=api_key, timeout=timeout, max_retries=2, **location)
    return AnthropicFoundry(azure_ad_token_provider=_entra_token_provider(), timeout=timeout, max_retries=2,
                            **location)


def build_llm_client(provider: str, model: str = DEFAULT_MODEL) -> LLMClient | None:
    """`rules` -> None; `anthropic` -> Claude API; `foundry` -> Claude on Foundry; `azure_openai` -> GPT on Foundry."""
    if provider not in PROVIDERS:
        raise ConfigurationError(f"AI_PROVIDER must be one of {sorted(PROVIDERS)}")
    pricing_model = os.environ.get("AI_PRICING_MODEL") or None
    if provider == "anthropic":
        return AnthropicLLMClient(model=model, pricing_model=pricing_model)
    if provider == "foundry":
        return AnthropicLLMClient(model=model, client=build_foundry_client(), pricing_model=pricing_model,
                                  provider="foundry")
    if provider == "azure_openai":
        effort = os.environ.get("AZURE_OPENAI_REASONING_EFFORT", "low")
        return AzureOpenAILLMClient(model, build_azure_openai_client(), pricing_model=pricing_model,
                                    reasoning_effort=effort)
    return None


_SECTION_RE = re.compile(r"^## (?P<name>.+?)\s*$", re.MULTILINE)


def load_prompt_sections(path: Path) -> dict[str, str]:
    """Splits a prompt.md file into its `## Section` blocks, returning the fenced text inside each section."""
    text = path.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    matches = list(_SECTION_RE.finditer(text))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[match.end():end]
        fenced = re.search(r"```(?:text)?\n(.*?)```", body, re.DOTALL)
        sections[match.group("name").strip().lower()] = (fenced.group(1) if fenced else body).strip()
    return sections
