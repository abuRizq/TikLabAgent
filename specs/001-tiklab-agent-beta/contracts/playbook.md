# Contract: Playbook

**Source**: Operating model §8, §9, §10, §13

A Playbook is a bounded intelligent unit for a specific operational domain. It is not a rigid script — it defines what evidence to collect, how to diagnose, what capsules to use, and when to escalate to advisory. Each playbook is registered in `PlaybookRegistry` and matched by intent.

## Protocol

```python
from typing import Protocol

from tiklab_agent.domain.models import (
    SessionContext,
    Intent,
    EvidenceBundle,
    DiagnosisResult,
    ActionPlan,
    PreflightResult,
    HealthCheck,
    RollbackPlan,
    PlaybookManifest,
)


class Playbook(Protocol):
    @property
    def manifest(self) -> PlaybookManifest:
        """Return the playbook's manifest (id, domain, intents, risk, thresholds)."""
        ...

    def supports(self, intent: Intent) -> bool:
        """Return True if this playbook handles the given intent type."""
        ...

    async def collect_evidence(self, ctx: SessionContext) -> EvidenceBundle:
        """Collect domain-specific evidence required for diagnosis.
        Uses ctx's RouterGateway for all router access."""
        ...

    async def diagnose(self, ctx: SessionContext) -> DiagnosisResult:
        """Analyze collected evidence. Generate hypotheses, rank them,
        determine if PlanReady or AdvisoryOnly."""
        ...

    async def build_plan(self, ctx: SessionContext) -> ActionPlan:
        """Compile diagnosis into an ActionPlan from this playbook's capsules.
        Called only when diagnosis outcome is PlanReady."""
        ...

    def validate_plan(self, plan: ActionPlan) -> None:
        """Validate that the plan satisfies all playbook constraints.
        Raises PlanValidationError on violation."""
        ...

    def preflight(
        self, ctx: SessionContext, plan: ActionPlan
    ) -> PreflightResult:
        """Run preflight drift check. Compare current targeted snapshots
        against the snapshots captured at plan compilation time."""
        ...

    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]:
        """Return the ordered list of post-execution health checks
        for the given plan."""
        ...

    def rollback_plan(self, plan: ActionPlan) -> RollbackPlan:
        """Return the rollback plan: inverse capsules in reverse order,
        plus any playbook-specific recovery capsules."""
        ...
```

## PlaybookRegistry

```python
class PlaybookRegistry:
    def register(self, playbook: Playbook) -> None:
        """Register a playbook. Raises on duplicate id."""
        ...

    def match(self, intent: Intent) -> list[Playbook]:
        """Return all playbooks that support the given intent,
        ordered by manifest priority."""
        ...

    def get(self, playbook_id: str) -> Playbook:
        """Return a playbook by id. Raises KeyError if not found."""
        ...

    def all(self) -> list[Playbook]:
        """Return all registered playbooks."""
        ...
```

## Invariants

- `collect_evidence()` never mutates router state.
- `diagnose()` never mutates router state.
- `build_plan()` is only called when `diagnose()` returns `DiagnosisOutcome.PLAN_READY`.
- `build_plan()` must produce capsules with deterministic inverses — if it cannot, it must raise rather than emit capsules without inverses.
- `preflight()` runs after approval, immediately before execution. A failed preflight invalidates the approval.
- A playbook that cannot build a safe plan must return `DiagnosisOutcome.ADVISORY_ONLY` from `diagnose()` rather than building a weak plan.

## Beta Playbooks

| Playbook ID | Domain | Supported Intents |
|-------------|--------|-------------------|
| `dual_wan_repair` | Connectivity Continuity | `internet_unstable`, `load_balancing_broken`, `failover_not_working`, `wan_asymmetric` |
| `hotspot_recovery` | Access Service Recovery | `hotspot_broken`, `captive_portal_down`, `hotspot_auth_failing`, `hotspot_dhcp_failing` |
| `user_access_repair` | Administrative Control Safety | `access_denied`, `user_locked_out`, `wrong_permissions`, `group_mismatch` |
