# Contract: ActionCapsule

**Source**: Operating model §8, §11

An ActionCapsule is a bounded, reversible, self-describing operation unit. Capsules constrain execution, not investigation. Each capsule emits structured `RouterCommandSpec` objects — never raw command strings. Every capsule declares its connectivity impact class before execution.

## Protocol

```python
from typing import Protocol

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    TargetSelector,
    Condition,
    SnapshotSpec,
    HealthCheck,
)


class ActionCapsule(Protocol):
    @property
    def id(self) -> str:
        """Unique capsule identifier (e.g., 'add_mangle_rule')."""
        ...

    def summary(self) -> str:
        """Human-readable description of what this capsule does."""
        ...

    def target_selector(self) -> TargetSelector:
        """The bounded object or selector this capsule targets."""
        ...

    def preconditions(self) -> list[Condition]:
        """Conditions that must be true before apply().
        Re-checked immediately before execution."""
        ...

    def before_snapshots(self) -> list[SnapshotSpec]:
        """Targeted snapshots to capture before apply() for drift detection."""
        ...

    def apply(self) -> list[RouterCommandSpec]:
        """The commands to execute. Returned as structured specs,
        never as raw strings."""
        ...

    def post_checks(self) -> list[HealthCheck]:
        """Health checks to run after apply() to verify success."""
        ...

    def inverse(self) -> list[RouterCommandSpec]:
        """The exact commands to undo apply(). Must be deterministic.
        Computed at plan compilation time, not at rollback time."""
        ...

    def connectivity_impact(self) -> ConnectivityImpact:
        """Declared connectivity impact class. Must be set before execution.
        Only NONE and EXPECTED_TRANSIENT_DISCONNECT are executable in beta."""
        ...

    def max_disconnect_seconds(self) -> int | None:
        """Maximum expected disconnect duration. Required when
        connectivity_impact is EXPECTED_TRANSIENT_DISCONNECT."""
        ...

    def risk_level(self) -> RiskLevel:
        """Risk classification. Plan risk must be within playbook limit."""
        ...
```

## Beta Capsule Inventory

### Dual-WAN Domain

| Capsule | Apply | Inverse | Impact | Risk |
|---------|-------|---------|--------|------|
| `AddMangleRule` | `/ip firewall mangle add ...` | `/ip firewall mangle remove [find comment=tiklab:...]` | none | low |
| `RemoveMangleRule` | `/ip firewall mangle remove [find comment=...]` | Re-add with captured parameters | none | medium |
| `UpdateRouteDistance` | `/ip route set [find ...] distance=N` | `/ip route set [find ...] distance=<original>` | none | low |
| `AddNatMasquerade` | `/ip firewall nat add ...` | `/ip firewall nat remove [find comment=tiklab:...]` | none | low |

### Hotspot Domain

| Capsule | Apply | Inverse | Impact | Risk |
|---------|-------|---------|--------|------|
| `RepairHotspotProfile` | `/ip hotspot profile set [find name=...] local-address=... dns-name=...` | Restore original values from snapshot | none | medium |
| `RepairBridgeBinding` | `/interface bridge port add bridge=... interface=...` | `/interface bridge port remove [find comment=tiklab:...]` | expected_transient_disconnect | medium |

### User Access Domain

| Capsule | Apply | Inverse | Impact | Risk |
|---------|-------|---------|--------|------|
| `AssignExistingUserToGroup` | `/user set [find name=...] group=...` | `/user set [find name=...] group=<original>` | none | medium |

## Invariants

- Every capsule that adds a RouterOS object uses a comment tag `tiklab:<session_id>:<capsule_id>` for unambiguous inverse targeting.
- `inverse()` is computed from `apply()` parameters and `before_snapshots()` results — it does not query the router at rollback time.
- `max_disconnect_seconds` must be set when `connectivity_impact` is `EXPECTED_TRANSIENT_DISCONNECT`. Validation enforced by `CapsuleDefinition` model validator.
- A capsule with `connectivity_impact` of `MANAGEMENT_PATH_CHANGE` or `UNSAFE_UNKNOWN` cannot be included in a beta `ActionPlan`. The `PlanCompiler` rejects such capsules.
- `preconditions()` are checked twice: once at plan compilation, once immediately before `apply()`. If the second check fails, execution stops without applying.
