"""Playbook protocol and registry."""

from tiklab_agent.playbooks.registry import PlaybookRegistry
from tiklab_agent.playbooks.dual_wan import DualWanRepairPlaybook


def get_default_registry() -> PlaybookRegistry:
    """Return a registry with all playbooks registered. Auto-register on import."""
    registry = PlaybookRegistry()
    registry.register(DualWanRepairPlaybook())
    return registry
