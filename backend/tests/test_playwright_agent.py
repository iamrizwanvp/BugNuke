import pytest
from runner.playwright_agent import validate_target

def test_browser_target_allowlist():
    validate_target("https://qa.example.test/orders", ["qa.example.test"])
    with pytest.raises(ValueError):
        validate_target("https://production.example.test", ["qa.example.test"])

def test_role_injection_uses_alias_and_broker_state_only():
    from runner.playwright_agent import inject_role
    class Context:
        def add_init_script(self, script): self.script = script
    result = inject_role(Context(), "sales_operator", lambda alias: {"storage_state": {}})
    assert result == {"role_alias": "sales_operator", "injected": True}
