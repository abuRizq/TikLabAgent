"""Synthetic test capsule and playbook for validating US2 plan/execute pipeline."""

from datetime import datetime

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, DiagnosisOutcome, RiskLevel
from tiklab_agent.domain.models import (
    ActionPlan,
    EvidenceBundle,
    HealthCheck,
    Hypothesis,
    Intent,
    PlaybookManifest,
    PreflightResult,
    RollbackPlan,
    SessionContext,
)
from tiklab_agent.domain.models import DiagnosisResult
from tiklab_agent.domain.models import TargetSelector

from tiklab_agent.actions.capsule import BaseCapsule
from tiklab_agent.playbooks.protocol import Playbook


class TestCapsule(BaseCapsule):
    """Minimal capsule with identity apply/inverse for pipeline validation."""

    @property
    def id(self) -> str:
        return "test_identity_capsule"

    def summary(self) -> str:
        return "Set system identity to test value (reversible)"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/system identity",
            match_field="name",
            match_value="*",
            comment_tag=self._comment_tag(),
        )

    def apply(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/system identity set name="tiklab-test-{self._session_id[:8]}"',
                comment=self._comment_tag(),
            )
        ]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify identity was set",
                check_command=RouterCommandSpec(command="/system identity print"),
                success_pattern="name:",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command='/system identity set name="MikroTik"',
                comment=self._comment_tag(),
            )
        ]


class TestPlaybook:
    """Minimal Playbook implementing the Protocol for pipeline validation."""

    _manifest = PlaybookManifest(
        id="test_playbook",
        name="Test Playbook",
        domain="testing",
        supported_intents=["test_intent", "identity_test", "load_balancing_broken"],
        risk_class=RiskLevel.LOW,
        requires_approval=True,
        default_confidence_threshold=0.5,
        max_plan_risk=RiskLevel.LOW,
        evidence_policy="minimal",
    )

    @property
    def manifest(self) -> PlaybookManifest:
        return self._manifest

    def supports(self, intent: Intent) -> bool:
        return intent.intent_type in self._manifest.supported_intents

    async def collect_evidence(self, ctx: SessionContext) -> EvidenceBundle:
        return ctx.evidence or EvidenceBundle()

    async def diagnose(self, ctx: SessionContext) -> DiagnosisResult:
        h = Hypothesis(
            id="h1",
            description="Test hypothesis",
            confidence_score=0.9,
            severity="low",
            evidence_refs=[],
        )
        return DiagnosisResult(
            hypotheses=[h],
            leading_hypothesis=h,
            outcome=DiagnosisOutcome.PLAN_READY,
            confidence=0.9,
            matched_playbook_id=self._manifest.id,
        )

    async def build_plan(self, ctx: SessionContext) -> ActionPlan:
        capsule = TestCapsule(ctx.id)
        from tiklab_agent.domain.models import CapsuleDefinition

        cap_def = CapsuleDefinition(
            id=capsule.id,
            summary=capsule.summary(),
            target_selector=capsule.target_selector(),
            preconditions=capsule.preconditions(),
            before_snapshots=capsule.before_snapshots(),
            commands=capsule.apply(),
            post_checks=capsule.post_checks(),
            inverse_steps=capsule.inverse(),
            connectivity_impact=capsule.connectivity_impact(),
            max_disconnect_seconds=capsule.max_disconnect_seconds(),
            risk_level=capsule.risk_level(),
        )
        fingerprint = ctx.router_identity.fingerprint if ctx.router_identity else "unknown"
        from datetime import timedelta

        return ActionPlan(
            id=f"plan-{ctx.id}",
            session_id=ctx.id,
            playbook_id=self._manifest.id,
            capsules=[cap_def],
            diagnosis_summary="Test repair",
            risk_level=RiskLevel.LOW,
            target_router_fingerprint=fingerprint,
            requires_approval=True,
            created_at=datetime.now(),
            expires_at=datetime.now() + timedelta(minutes=10),
        )

    def validate_plan(self, plan: ActionPlan) -> None:
        pass

    def preflight(
        self, ctx: SessionContext, plan: ActionPlan
    ) -> PreflightResult:
        return PreflightResult(
            passed=True,
            identity_verified=bool(ctx.router_identity),
        )

    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Test health check",
                check_command=RouterCommandSpec(command="/system identity print"),
                success_pattern="name:",
            )
        ]

    def rollback_plan(self, plan: ActionPlan) -> RollbackPlan:
        inverse = list(reversed(plan.capsules))
        return RollbackPlan(
            plan_id=plan.id,
            inverse_capsules=inverse,
            recovery_capsules=[],
        )
