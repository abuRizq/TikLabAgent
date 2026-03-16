"""Playbook protocol for bounded operational domains."""

from typing import Protocol

from tiklab_agent.domain.models import (
    ActionPlan,
    EvidenceBundle,
    HealthCheck,
    Intent,
    PlaybookManifest,
    PreflightResult,
    RollbackPlan,
    SessionContext,
)

from tiklab_agent.domain.models import DiagnosisResult


class PlanValidationError(Exception):
    """Raised when a plan fails playbook constraints."""


class Playbook(Protocol):
    """Bounded intelligent unit for a specific operational domain."""

    @property
    def manifest(self) -> PlaybookManifest:
        """Return the playbook's manifest."""
        ...

    def supports(self, intent: Intent) -> bool:
        """Return True if this playbook handles the given intent type."""
        ...

    async def collect_evidence(self, ctx: SessionContext) -> EvidenceBundle:
        """Collect domain-specific evidence required for diagnosis."""
        ...

    async def diagnose(self, ctx: SessionContext) -> DiagnosisResult:
        """Analyze collected evidence. Generate hypotheses, rank them."""
        ...

    async def build_plan(self, ctx: SessionContext) -> ActionPlan:
        """Compile diagnosis into an ActionPlan from this playbook's capsules."""
        ...

    def validate_plan(self, plan: ActionPlan) -> None:
        """Validate that the plan satisfies all playbook constraints."""
        ...

    def preflight(
        self, ctx: SessionContext, plan: ActionPlan
    ) -> PreflightResult:
        """Run preflight drift check."""
        ...

    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]:
        """Return the ordered list of post-execution health checks."""
        ...

    def rollback_plan(self, plan: ActionPlan) -> RollbackPlan:
        """Return the rollback plan: inverse capsules in reverse order."""
        ...
