"""One safe provider-to-MCP tool turn; ordinary execution does not require this."""

from .ai_contracts import AIAdapter, AIRequest, AIResponse
from .mcp_bridge import MCPBridge, ToolCall


class MCPRuntimeError(RuntimeError):
    pass


def execute_tool_turn(adapter: AIAdapter, bridge: MCPBridge, request: AIRequest) -> tuple[AIResponse, list[dict]]:
    """Let a provider request approved tools, then invoke them through the bridge."""
    response = adapter.complete(request)
    results = []
    for call in response.tool_calls:
        try:
            results.append({"name": call["name"], "result": bridge.call(ToolCall(name=call["name"], arguments=call.get("arguments", {})))})
        except Exception as error:
            raise MCPRuntimeError("MCP tool invocation was rejected.") from error
    return response, results
