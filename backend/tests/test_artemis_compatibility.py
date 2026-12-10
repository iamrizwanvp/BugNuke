from backend.ai_contracts import Capability, ModelConfig, ProviderKind
from backend.artemis_compatibility import validate_artemis_model

def test_flash_requires_text_and_tools():
    result = validate_artemis_model(ModelConfig(provider=ProviderKind.GEMINI, model="flash", capabilities=frozenset({Capability.TEXT})))
    assert not result.compatible
    assert Capability.TOOLS in result.missing

def test_pro_requires_reasoning():
    result = validate_artemis_model(ModelConfig(provider=ProviderKind.GEMINI, model="pro", capabilities=frozenset({Capability.TEXT, Capability.TOOLS})), "pro")
    assert not result.compatible
    assert Capability.REASONING in result.missing
