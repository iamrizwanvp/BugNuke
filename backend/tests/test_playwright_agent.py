import pytest
from runner.playwright_agent import validate_target

def test_browser_target_allowlist():
    validate_target("https://qa.example.test/orders", ["qa.example.test"])
    with pytest.raises(ValueError):
        validate_target("https://production.example.test", ["qa.example.test"])
