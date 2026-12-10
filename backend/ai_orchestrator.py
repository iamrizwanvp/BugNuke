"""Safe provider-neutral orchestration primitives used before real adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from uuid import uuid4

from .ai_contracts import AIAdapter, AIRequest, AIResponse, AgentPolicy, ModelConfig, missing_capabilities


class AIUnavailable(RuntimeError):
    """No configured model can satisfy the task or connection policy."""


@dataclass
class UsageLedger:
    """Small deterministic ledger; persistence belongs to the later database slice."""

    used: dict[str, int]

    def __init__(self):
        self.used = {}

    def reserve(self, policy: AgentPolicy, units: int) -> None:
        if policy.monthly_budget_units and self.used.get(policy.name, 0) + units > policy.monthly_budget_units:
            raise AIUnavailable("The agent policy budget would be exceeded.")
        self.used[policy.name] = self.used.get(policy.name, 0) + units


class MockAdapter:
    """Deterministic adapter for contract and fallback tests; never calls a provider."""

    def __init__(self, config: ModelConfig, *, healthy: bool = True):
        self.config = config
        self.healthy = healthy

    def connection_test(self) -> tuple[bool, str]:
        return (True, "mock adapter ready") if self.healthy else (False, "mock provider unavailable")

    def complete(self, request: AIRequest) -> AIResponse:
        return AIResponse(
            provider=self.config.provider,
            model=self.config.model,
            text="Mock response: " + request.prompt[:240],
            input_units=request.estimated_input_units,
            output_units=min(request.estimated_output_units, self.config.max_output_tokens),
            request_id=str(uuid4()),
        )


class AIOrchestrator:
    def __init__(self, adapters: dict[tuple[str, str], AIAdapter], ledger: UsageLedger | None = None, usage_recorder: Callable[[AgentPolicy, AIResponse], None] | None = None, persisted_units: Callable[[AgentPolicy], int] | None = None):
        self.adapters = adapters
        self.ledger = ledger or UsageLedger()
        self.usage_recorder = usage_recorder
        self.persisted_units = persisted_units

    def _adapter(self, config: ModelConfig) -> AIAdapter:
        try:
            return self.adapters[(config.provider.value, config.model)]
        except KeyError as error:
            raise AIUnavailable(f"No adapter is configured for {config.provider.value}/{config.model}.") from error

    def connection_tests(self, policy: AgentPolicy) -> list[dict[str, str | bool]]:
        results = []
        for config in (policy.primary, *policy.fallbacks):
            ok, message = self._adapter(config).connection_test()
            results.append({"provider": config.provider.value, "model": config.model, "healthy": ok, "message": message})
        return results

    def complete(self, policy: AgentPolicy, request: AIRequest) -> AIResponse:
        if any(tool not in policy.allowed_tools for tool in request.tool_names):
            raise AIUnavailable("The requested MCP tool is not allowed by this agent policy.")
        estimate = request.estimated_input_units + request.estimated_output_units
        last_error = "No compatible model configured."
        for config in (policy.primary, *policy.fallbacks):
            missing = missing_capabilities(config, request)
            if missing:
                last_error = f"{config.provider.value}/{config.model} lacks: {', '.join(sorted(item.value for item in missing))}."
                continue
            adapter = self._adapter(config)
            healthy, message = adapter.connection_test()
            if not healthy:
                last_error = message
                continue
            if self.persisted_units is not None and policy.monthly_budget_units:
                if self.persisted_units(policy) + estimate > policy.monthly_budget_units:
                    raise AIUnavailable("The persisted agent policy budget would be exceeded.")
            self.ledger.reserve(policy, estimate)
            response = adapter.complete(request)
            if self.usage_recorder is not None:
                self.usage_recorder(policy, response)
            return response
        raise AIUnavailable(last_error)
