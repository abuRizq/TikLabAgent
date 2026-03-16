"""Unit tests for PlanCompiler and ConstraintField."""

from datetime import datetime, timedelta

import pytest

from tiklab_agent.domain.enums import ConnectivityImpact, DiagnosisOutcome, RiskLevel
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    ActionPlan,
    CapsuleDefinition,
    DiagnosisResult,
    EvidenceBundle,
    Hypothesis,
    SessionContext,
    TargetSelector,
)
from tiklab_agent.domain.models import HealthCheck, RouterCommandSpec
from tiklab_agent.planning.constraint import (
    evaluate_execution_eligibility,
    is_executable_connectivity_impact,
    validate_capsules_for_execution,
)
from tiklab_agent.planning.compiler import PlanCompilationError, compile_plan
from tests.mocks.test_playbook import TestPlaybook


@pytest.fixture
def session_context():
    """Minimal session context for plan compilation."""
    now = datetime.now()
    identity = RouterIdentity(
        identity="test-router",
        serial_number="SN001",
        board_name="CHR",
        version="7.0",
    )
    return SessionContext(
        id="test-session-123",
        phase="converge",
        problem_description="test",
        router_identity=identity,
        evidence=EvidenceBundle(),
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def diagnosis_plan_ready():
    """Diagnosis with PLAN_READY outcome."""
    h = Hypothesis(
        id="h1",
        description="Test",
        confidence_score=0.9,
        severity="low",
        evidence_refs=[],
    )
    return DiagnosisResult(
        hypotheses=[h],
        leading_hypothesis=h,
        outcome=DiagnosisOutcome.PLAN_READY,
        confidence=0.9,
        matched_playbook_id="test_playbook",
    )


@pytest.mark.asyncio
async def test_compile_plan_produces_action_plan(session_context, diagnosis_plan_ready):
    """compile_plan produces ActionPlan with correct metadata."""
    playbook = TestPlaybook()
    plan = await compile_plan(
        session_context,
        diagnosis_plan_ready,
        playbook,
        approval_expiry_seconds=600,
    )
    assert plan.id.startswith("plan-")
    assert plan.session_id == session_context.id
    assert plan.playbook_id == "test_playbook"
    assert len(plan.capsules) == 1
    assert plan.target_router_fingerprint == session_context.router_identity.fingerprint
    assert plan.expires_at is not None
    assert plan.plan_hash


@pytest.mark.asyncio
async def test_evaluate_eligibility_plan_ready(diagnosis_plan_ready):
    """evaluate_execution_eligibility returns True for valid PLAN_READY."""
    playbook = TestPlaybook()
    eligible, reason = evaluate_execution_eligibility(
        diagnosis_plan_ready,
        playbook,
        confidence_threshold=0.80,
    )
    assert eligible is True
    assert reason is None


def test_validate_capsules_rejects_missing_inverse():
    """validate_capsules_for_execution rejects capsule without inverse."""
    cap = CapsuleDefinition(
        id="bad",
        summary="Bad",
        target_selector=TargetSelector(resource_path="/x", match_field="a", match_value="b"),
        commands=[RouterCommandSpec(command="/x add")],
        post_checks=[HealthCheck(description="c", check_command=RouterCommandSpec(command="/x print"), success_pattern="x")],
        inverse_steps=[],
    )
    valid, reason = validate_capsules_for_execution([cap])
    assert valid is False
    assert "inverse" in reason.lower()


def test_is_executable_connectivity_impact():
    """Only NONE and EXPECTED_TRANSIENT_DISCONNECT are executable."""
    assert is_executable_connectivity_impact(ConnectivityImpact.NONE) is True
    assert is_executable_connectivity_impact(ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT) is True
    assert is_executable_connectivity_impact(ConnectivityImpact.MANAGEMENT_PATH_CHANGE) is False
    assert is_executable_connectivity_impact(ConnectivityImpact.UNSAFE_UNKNOWN) is False
