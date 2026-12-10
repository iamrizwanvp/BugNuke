"""Provider-neutral MCP tool bridge with fail-closed permissions."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol
from pydantic import BaseModel, ConfigDict, Field


class Risk(StrEnum):
    READ = "read_only"
    CONTROLLED = "controlled"
    HIGH = "high_impact"


class Tool(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=1000)
    input_schema: dict[str, Any]
    risk: Risk = Risk.READ


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Transport(Protocol):
    def list_tools(self) -> list[Tool]: ...
    def call_tool(self, call: ToolCall, timeout: float) -> dict[str, Any]: ...


class BridgeError(RuntimeError):
    pass


class MCPBridge:
    def __init__(self, transport: Transport, *, allowed_tools: set[str], approved_high_impact: set[str] | None = None, max_result_bytes: int = 256_000):
        self.transport = transport
        self.allowed_tools = allowed_tools
        self.approved_high_impact = approved_high_impact or set()
        self.max_result_bytes = max_result_bytes
        self._tools: dict[str, Tool] = {}

    def discover(self) -> list[Tool]:
        tools = self.transport.list_tools()
        self._tools = {tool.name: tool for tool in tools}
        return [tool for tool in tools if tool.name in self.allowed_tools]

    def call(self, call: ToolCall, *, timeout: float = 10.0) -> dict[str, Any]:
        tool = self._tools.get(call.name)
        if tool is None:
            raise BridgeError("Tool is not advertised by the MCP server.")
        if call.name not in self.allowed_tools:
            raise BridgeError("Tool is not allowed by the agent policy.")
        if tool.risk == Risk.HIGH and call.name not in self.approved_high_impact:
            raise BridgeError("High-impact tool requires explicit approval.")
        result = self.transport.call_tool(call, timeout)
        if len(str(result).encode()) > self.max_result_bytes:
            raise BridgeError("MCP result exceeds the configured size limit.")
        return result


class MockMCPTransport:
    def __init__(self, tools: list[Tool]):
        self.tools = tools
        self.calls: list[ToolCall] = []

    def list_tools(self) -> list[Tool]:
        return self.tools

    def call_tool(self, call: ToolCall, timeout: float) -> dict[str, Any]:
        self.calls.append(call)
        return {"ok": True, "tool": call.name, "arguments": call.arguments}
