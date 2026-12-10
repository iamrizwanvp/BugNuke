"""Capability-gated ARTEMIS model validation.

This validates configured policy capabilities before an ARTEMIS job is queued;
it deliberately does not claim that a provider supports native MCP unless its
model configuration explicitly advertises that capability.
"""
from dataclasses import dataclass
from .ai_contracts import Capability, ModelConfig

@dataclass(frozen=True)
class ArtemisCompatibility:
    compatible: bool
    missing: tuple[Capability, ...]
    message: str

def validate_artemis_model(config: ModelConfig, profile: str = "flash") -> ArtemisCompatibility:
    required = {Capability.TEXT, Capability.TOOLS}
    if profile.lower() == "pro":
        required.add(Capability.REASONING)
    missing = tuple(sorted(required - set(config.capabilities), key=lambda item: item.value))
    if missing:
        return ArtemisCompatibility(False, missing, "Configured ARTEMIS model lacks required capabilities.")
    return ArtemisCompatibility(True, (), "Configured ARTEMIS model satisfies the selected capability policy.")
