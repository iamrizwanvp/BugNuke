"""Small provider adapter layer; network transport is injected for safe testing."""

from __future__ import annotations

import json
from urllib.request import Request, urlopen
from typing import Any, Callable
from uuid import uuid4

from .ai_contracts import AIRequest, AIResponse, ModelConfig, ProviderKind


class ProviderAdapterError(RuntimeError):
    pass


Transport = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


def probe_provider(provider: str, model: str, endpoint: str | None, credential: str, opener=urlopen) -> dict[str, Any]:
    """Perform a bounded, provider-specific health/model probe without exposing secrets."""
    base = (endpoint or {
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
        "openai": "https://api.openai.com/v1",
        "openrouter": "https://openrouter.ai/api/v1",
        "xai": "https://api.x.ai/v1",
        "ollama": "http://127.0.0.1:11434",
    }.get(provider, "")).rstrip("/")
    if not base:
        raise ProviderAdapterError("A provider endpoint is required for this adapter.")
    if provider == "gemini":
        url = base + "/models?key=" + credential
        headers = {"accept": "application/json"}
    elif provider == "ollama":
        url, headers = base + "/api/tags", {"accept": "application/json"}
    elif provider == "anthropic":
        # Anthropic has no stable public model-list endpoint; use a harmless bounded metadata request.
        url, headers = base + "/v1/messages", {"accept": "application/json", "x-api-key": credential, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    else:
        url, headers = base + "/models", {"accept": "application/json", "authorization": "Bearer " + credential}
    request = Request(url, headers=headers, method="GET" if provider != "anthropic" else "POST")
    if provider == "anthropic":
        request.data = json.dumps({"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "health"}]}).encode()
    with opener(request, timeout=10) as result:
        payload = json.loads(result.read(1024 * 1024))
    models = payload.get("models", []) if isinstance(payload, dict) else []
    if provider == "ollama":
        names = [item.get("name", "") for item in models]
    elif provider == "gemini":
        names = [item.get("name", "") for item in models]
    else:
        names = [item.get("id", "") for item in models]
    return {"model_found": any(name == model or name.endswith("/" + model) or name.endswith(model) for name in names), "models_seen": len(names)}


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
