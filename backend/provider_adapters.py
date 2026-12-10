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
    def __init__(self, config: ModelConfig, endpoint: str, credential: str, transport: Transport):
        self.config = config
        self.endpoint = endpoint.rstrip("/")
        self._credential = credential
        self._transport = transport

    def _headers(self) -> dict[str, str]:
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
            return {"contents": [{"role": "user", "parts": [{"text": request.prompt}]}], "generationConfig": {"maxOutputTokens": self.config.max_output_tokens}}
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
        except Exception as error:
            raise ProviderAdapterError("Provider request failed.") from error
        text = self._text(raw)
        return AIResponse(provider=self.config.provider, model=self.config.model, text=text, tool_calls=tuple(self._tool_calls(raw)), request_id=str(raw.get("id", uuid4())), input_units=request.estimated_input_units, output_units=min(request.estimated_output_units, self.config.max_output_tokens))

    def _text(self, response: dict[str, Any]) -> str:
        if self.config.provider == ProviderKind.GEMINI:
            return str(response.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", ""))
        if self.config.provider == ProviderKind.ANTHROPIC:
            return str(response.get("content", [{}])[0].get("text", ""))
        return str(response.get("choices", [{}])[0].get("message", {}).get("content", ""))

    def _tool_calls(self, response: dict[str, Any]) -> list[dict[str, Any]]:
        if self.config.provider == ProviderKind.GEMINI:
            calls = []
            for part in response.get("candidates", [{}])[0].get("content", {}).get("parts", []):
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
