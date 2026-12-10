import unittest

from backend.mcp_bridge import BridgeError, MCPBridge, MockMCPTransport, Risk, Tool, ToolCall


class MCPBridgeTests(unittest.TestCase):
    def setUp(self):
        self.transport = MockMCPTransport([
            Tool(name="artemis.screen", description="Read screen", input_schema={"type": "object"}),
            Tool(name="artemis.tap", description="Tap screen", input_schema={"type": "object"}, risk=Risk.CONTROLLED),
            Tool(name="artemis.install_apk", description="Install APK", input_schema={"type": "object"}, risk=Risk.HIGH),
        ])

    def test_discovery_filters_policy_tools(self):
        bridge = MCPBridge(self.transport, allowed_tools={"artemis.screen"})
        self.assertEqual([t.name for t in bridge.discover()], ["artemis.screen"])

    def test_unknown_or_disallowed_tools_fail_closed(self):
        bridge = MCPBridge(self.transport, allowed_tools={"artemis.screen"})
        bridge.discover()
        with self.assertRaisesRegex(BridgeError, "not allowed"):
            bridge.call(ToolCall(name="artemis.tap"))
        with self.assertRaisesRegex(BridgeError, "not advertised"):
            bridge.call(ToolCall(name="shell.exec"))

    def test_high_impact_requires_approval(self):
        bridge = MCPBridge(self.transport, allowed_tools={"artemis.install_apk"})
        bridge.discover()
        with self.assertRaisesRegex(BridgeError, "approval"):
            bridge.call(ToolCall(name="artemis.install_apk"))
        approved = MCPBridge(self.transport, allowed_tools={"artemis.install_apk"}, approved_high_impact={"artemis.install_apk"})
        approved.discover()
        self.assertTrue(approved.call(ToolCall(name="artemis.install_apk"))["ok"])

    def test_result_size_is_bounded(self):
        bridge = MCPBridge(self.transport, allowed_tools={"artemis.screen"}, max_result_bytes=10)
        bridge.discover()
        with self.assertRaisesRegex(BridgeError, "size"):
            bridge.call(ToolCall(name="artemis.screen", arguments={"large": "value"}))


if __name__ == "__main__":
    unittest.main()
