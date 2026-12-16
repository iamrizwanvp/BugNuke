"""Provider-neutral AI contracts. Adapters must keep credentials outside these models."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol
from pydantic import BaseModel, ConfigDict, Field


class Capability(StrEnum):
    TEXT = "text_generation"
    STRUCTURED = "structured_output"
    TOOLS = "tool_calling"
    VISION = "vision_input"
    STREAMING = "streaming"
    REASONING = "reasoning_controls"
    NATIVE_MCP = "native_mcp"


class ProviderKind(StrEnum):
    GEMINI = "gemini"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    OPENROUTER = "openrouter"
    XAI = "xai"
    OLLAMA = "ollama"
    CUSTOM = "custom"


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    adapter_id: str | None = None
    provider: ProviderKind
    model: str = Field(min_length=1, max_length=200)
    capabilities: frozenset[Capability] = frozenset({Capability.TEXT})
    max_context_tokens: int = Field(default=8192, ge=1)
    max_output_tokens: int = Field(default=2048, ge=1)


class AgentPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str = Field(min_length=1, max_length=100)
    primary: ModelConfig
    fallbacks: tuple[ModelConfig, ...] = ()
    allowed_tools: frozenset[str] = frozenset()
    monthly_budget_units: int = Field(default=0, ge=0)


class AIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    task_id: str = Field(min_length=1, max_length=120)
    prompt: str = Field(min_length=1, max_length=200_000)
    required: frozenset[Capability] = frozenset({Capability.TEXT})
    tool_names: tuple[str, ...] = ()
    estimated_input_units: int = Field(default=0, ge=0)
    estimated_output_units: int = Field(default=0, ge=0)


class AIResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    provider: ProviderKind
    model: str
    text: str
    tool_calls: tuple[dict[str, Any], ...] = ()
    input_units: int = Field(default=0, ge=0)
    output_units: int = Field(default=0, ge=0)
    request_id: str


class AIAdapter(Protocol):
    config: ModelConfig

    def connection_test(self) -> tuple[bool, str]: ...

    def complete(self, request: AIRequest) -> AIResponse: ...


def missing_capabilities(config: ModelConfig, request: AIRequest) -> frozenset[Capability]:
    return request.required - config.capabilities
