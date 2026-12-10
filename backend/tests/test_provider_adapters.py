import unittest

from backend.ai_contracts import AIRequest, Capability, ModelConfig, ProviderKind
from backend.provider_adapters import adapter_for


class ProviderAdapterTests(unittest.TestCase):
    def test_openai_compatible_request_is_normalized(self):
        seen = {}
        def transport(url, headers, payload):
            seen.update({"url": url, "headers": headers, "payload": payload})
            return {"id": "req-1", "choices": [{"message": {"content": "ok"}}]}
        config = ModelConfig(provider=ProviderKind.OPENAI, model="test", capabilities=frozenset({Capability.TEXT, Capability.TOOLS}))
        response = adapter_for(config, "https://provider.test/chat", "secret", transport).complete(AIRequest(task_id="t", prompt="hello", tool_names=("screen",)))
        self.assertEqual(response.text, "ok")
        self.assertEqual(seen["payload"]["tools"][0]["function"]["name"], "screen")
        self.assertNotIn("secret", str(seen["payload"]))

    def test_gemini_and_anthropic_response_shapes_normalize(self):
        def transport(url, headers, payload):
            if "gemini" in url:
                return {"candidates": [{"content": {"parts": [{"text": "gemini"}]}}]}
            return {"content": [{"text": "claude"}]}
        for provider, expected, url in ((ProviderKind.GEMINI, "gemini", "https://gemini.test"), (ProviderKind.ANTHROPIC, "claude", "https://anthropic.test")):
            config = ModelConfig(provider=provider, model="test")
            self.assertEqual(adapter_for(config, url, "secret", transport).complete(AIRequest(task_id="t", prompt="hello")).text, expected)

    def test_missing_credential_is_rejected(self):
        config = ModelConfig(provider=ProviderKind.OLLAMA, model="local")
        with self.assertRaisesRegex(RuntimeError, "credential"):
            adapter_for(config, "http://localhost", "", lambda *_: {})


if __name__ == "__main__":
    unittest.main()
