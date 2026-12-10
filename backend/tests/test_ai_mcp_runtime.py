import unittest

from backend.ai_contracts import AIRequest, Capability, ModelConfig, ProviderKind
from backend.ai_mcp_runtime import execute_tool_turn
from backend.mcp_bridge import MCPBridge, MockMCPTransport, Tool
from backend.provider_adapters import adapter_for


class AIMCPRuntimeTests(unittest.TestCase):
    def test_function_call_uses_mcp_bridge_policy(self):
        def transport(url, headers, payload):
            return {"choices": [{"message": {"tool_calls": [{"function": {"name": "artemis.screen", "arguments": "{}"}}]}}]}
        config = ModelConfig(provider=ProviderKind.OPENAI, model="test", capabilities=frozenset({Capability.TEXT, Capability.TOOLS}))
        adapter = adapter_for(config, "https://provider.test", "secret", transport)
        bridge = MCPBridge(MockMCPTransport([Tool(name="artemis.screen", description="screen", input_schema={"type": "object"})]), allowed_tools={"artemis.screen"})
        bridge.discover()
        _, results = execute_tool_turn(adapter, bridge, AIRequest(task_id="t", prompt="inspect", tool_names=("artemis.screen",)))
        self.assertEqual(results[0]["result"]["tool"], "artemis.screen")


if __name__ == "__main__":
    unittest.main()
