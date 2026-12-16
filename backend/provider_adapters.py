"""Small provider adapter layer; network transport is injected for safe testing."""

from __future__ import annotations

import json
from typing import Any, Callable
from uuid import uuid4

from .ai_contracts import AIRequest, AIResponse, ModelConfig, ProviderKind


class ProviderAdapterError(RuntimeError):
    pass


Transport = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


class HTTPProviderAdapter:
    direct_completion = True
    def __init__(self, config: ModelConfig, endpoint: str, credential: str, transport: Transport):
        self.config = config
        self.endpoint = endpoint.rstrip("/")
        self._credential = credential
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        if self.config.provider == ProviderKind.GEMINI:
            return {"content-type": "application/json", "x-goog-api-key": self._credential}
        if self.config.provider == ProviderKind.ANTHROPIC:
            return {"content-type": "application/json", "x-api-key": self._credential, "anthropic-version": "2023-06-01"}
        if not self._credential:
            return {"content-type": "application/json"}
        return {"content-type": "application/json", "authorization": "Bearer " + self._credential}

    def _payload(self, request: AIRequest) -> dict[str, Any]:
        messages = [{"role": "user", "content": request.prompt}]
        tools = [{"type": "function", "function": {"name": name, "parameters": {"type": "object"}}} for name in request.tool_names]
        if self.config.provider == ProviderKind.ANTHROPIC:
            payload = {"model": self.config.model, "max_tokens": self.config.max_output_tokens, "messages": messages}
            if tools:
                payload["tools"] = tools
            return payload
        if self.config.provider == ProviderKind.GEMINI:
            generation = {"maxOutputTokens": self.config.max_output_tokens}
            if request.task_id == "case-drafts":
                generation["responseMimeType"] = "application/json"
                if self.config.model.startswith("gemini-2.5-flash"):
                    generation["thinkingConfig"] = {"thinkingBudget": 0}
            return {"contents": [{"role": "user", "parts": [{"text": request.prompt}]}], "generationConfig": generation}
        payload = {"model": self.config.model, "messages": messages, "max_tokens": self.config.max_output_tokens}
        if tools:
            payload["tools"] = tools
        return payload

    def connection_test(self) -> tuple[bool, str]:
        try:
            response = self._transport(self.endpoint, self._headers(), self._payload(AIRequest(task_id="health", prompt="health check", estimated_output_units=1)))
        except Exception:
            return False, "Provider connection failed."
        return (True, "Provider responded.") if isinstance(response, dict) else (False, "Provider returned an invalid response.")

    def complete(self, request: AIRequest) -> AIResponse:
        try:
            raw = self._transport(self.endpoint, self._headers(), self._payload(request))
            if "error" in raw:
                raise ProviderAdapterError("The provider rejected this request.")
            usage = raw.get("usageMetadata") or raw.get("usage") or {}
            inputs = usage.get("promptTokenCount", usage.get("prompt_tokens", usage.get("input_tokens", request.estimated_input_units)))
            outputs = usage.get("candidatesTokenCount", usage.get("completion_tokens", usage.get("output_tokens", request.estimated_output_units)))
            if "totalTokenCount" in usage:
                outputs = max(0, usage["totalTokenCount"] - inputs)
            return AIResponse(provider=self.config.provider, model=self.config.model,
                text=self._text(raw), tool_calls=tuple(self._tool_calls(raw)),
                request_id=str(raw.get("id", uuid4())), input_units=inputs, output_units=outputs)
        except ProviderAdapterError:
            raise
        except Exception:
            raise ProviderAdapterError("Provider request failed. Check the model and connection in Settings.") from None

    def _text(self, response: dict[str, Any]) -> str:
        if self.config.provider == ProviderKind.GEMINI:
            parts = (response.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if self.config.provider == ProviderKind.ANTHROPIC:
            return "".join(p.get("text", "") for p in response.get("content", []))
        return str(response.get("choices", [{}])[0].get("message", {}).get("content", ""))

    def _tool_calls(self, response: dict[str, Any]) -> list[dict[str, Any]]:
        if self.config.provider == ProviderKind.GEMINI:
            calls = []
            for part in (response.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
                if "functionCall" in part:
                    calls.append({"name": part["functionCall"].get("name", ""), "arguments": part["functionCall"].get("args", {})})
            return calls
        if self.config.provider == ProviderKind.ANTHROPIC:
            return [{"name": item.get("name", ""), "arguments": item.get("input", {})} for item in response.get("content", []) if item.get("type") == "tool_use"]
        return [{"name": item.get("function", {}).get("name", ""), "arguments": json.loads(item.get("function", {}).get("arguments", "{}"))} for item in response.get("choices", [{}])[0].get("message", {}).get("tool_calls", [])]


def adapter_for(config: ModelConfig, endpoint: str, credential: str, transport: Transport) -> HTTPProviderAdapter:
    """All supported providers use this normalized boundary; endpoint paths are config, not code."""
    if not credential:
        raise ProviderAdapterError("Provider credential is required outside local-only mode.")
    return HTTPProviderAdapter(config, endpoint, credential, transport)
