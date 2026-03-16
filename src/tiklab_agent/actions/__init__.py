"""Action capsules for bounded router operations."""

from tiklab_agent.actions.capsule import ActionCapsule, BaseCapsule
from tiklab_agent.actions.mangle import AddMangleRule, RemoveMangleRule
from tiklab_agent.actions.route import UpdateRouteDistance
from tiklab_agent.actions.firewall import AddNatMasquerade, InsertFirewallRule
from tiklab_agent.actions.hotspot_caps import RepairBridgeBinding, RepairHotspotProfile
from tiklab_agent.actions.user_caps import AssignExistingUserToGroup

__all__ = [
    "ActionCapsule",
    "BaseCapsule",
    "AddMangleRule",
    "RemoveMangleRule",
    "UpdateRouteDistance",
    "AddNatMasquerade",
    "InsertFirewallRule",
    "RepairHotspotProfile",
    "RepairBridgeBinding",
    "AssignExistingUserToGroup",
]
