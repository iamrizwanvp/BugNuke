import unittest

from backend.ai_contracts import AIRequest, AgentPolicy, Capability, ModelConfig, ProviderKind
from backend.ai_orchestrator import AIOrchestrator, AIUnavailable, MockAdapter, UsageLedger


def model(provider, name, *capabilities):
    return ModelConfig(provider=provider, model=name, capabilities=frozenset(capabilities or (Capability.TEXT,)))


class AIOrchestratorTests(unittest.TestCase):
    def test_uses_compatible_fallback_without_changing_request(self):
        primary = model(ProviderKind.GEMINI, "vision", Capability.TEXT)
        fallback = model(ProviderKind.OLLAMA, "local-vision", Capability.TEXT, Capability.VISION)
        policy = AgentPolicy(name="failure-analysis", primary=primary, fallbacks=(fallback,))
        orchestrator = AIOrchestrator({("gemini", "vision"): MockAdapter(primary), ("ollama", "local-vision"): MockAdapter(fallback)})
        request = AIRequest(task_id="run-1", prompt="inspect screenshot", required=frozenset({Capability.VISION}), estimated_input_units=3, estimated_output_units=2)
        response = orchestrator.complete(policy, request)
        self.assertEqual(response.provider, ProviderKind.OLLAMA)
        self.assertEqual(orchestrator.ledger.used["failure-analysis"], 5)

    def test_rejects_unallowed_tools_before_provider_call(self):
        config = model(ProviderKind.OPENAI, "tools", Capability.TEXT, Capability.TOOLS)
        orchestrator = AIOrchestrator({("openai", "tools"): MockAdapter(config)})
        with self.assertRaisesRegex(AIUnavailable, "not allowed"):
            orchestrator.complete(AgentPolicy(name="safe", primary=config), AIRequest(task_id="x", prompt="read", tool_names=("artemis.screen",)))

    def test_budget_is_hard_limit(self):
        config = model(ProviderKind.OLLAMA, "local")
        ledger = UsageLedger()
        orchestrator = AIOrchestrator({("ollama", "local"): MockAdapter(config)}, ledger)
        policy = AgentPolicy(name="planner", primary=config, monthly_budget_units=4)
        request = AIRequest(task_id="x", prompt="plan", estimated_input_units=3, estimated_output_units=2)
        with self.assertRaisesRegex(AIUnavailable, "budget"):
            orchestrator.complete(policy, request)

    def test_connection_tests_are_provider_neutral(self):
        config = model(ProviderKind.CUSTOM, "internal")
        orchestrator = AIOrchestrator({("custom", "internal"): MockAdapter(config)})
        self.assertEqual(orchestrator.connection_tests(AgentPolicy(name="custom", primary=config))[0]["healthy"], True)

    def test_records_usage_after_completion(self):
        config = model(ProviderKind.OLLAMA, "local")
        recorded = []
        policy = AgentPolicy(name="planner", primary=config)
        orchestrator = AIOrchestrator({("ollama", "local"): MockAdapter(config)}, usage_recorder=lambda p, r: recorded.append((p.name, r.input_units, r.output_units)))
        orchestrator.complete(policy, AIRequest(task_id="x", prompt="plan", estimated_input_units=2, estimated_output_units=3))
        self.assertEqual(recorded, [("planner", 2, 3)])

    def test_persisted_budget_is_checked_before_provider_call(self):
        config = model(ProviderKind.OLLAMA, "local")
        policy = AgentPolicy(name="planner", primary=config, monthly_budget_units=4)
        orchestrator = AIOrchestrator({("ollama", "local"): MockAdapter(config)}, persisted_units=lambda _: 3)
        with self.assertRaisesRegex(AIUnavailable, "persisted"):
            orchestrator.complete(policy, AIRequest(task_id="x", prompt="plan", estimated_input_units=2))


if __name__ == "__main__":
    unittest.main()
