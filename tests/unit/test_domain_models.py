"""Unit tests for domain models."""

from datetime import datetime, timedelta

import pytest

from tiklab_agent.domain.commands import RouterCommandSpec, RouterCommandResult
from tiklab_agent.domain.enums import (
    ConnectivityImpact,
    DiagnosisOutcome,
    FlowPhase,
    RiskLevel,
)
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    ActionPlan,
    ApprovalTicket,
    CapsuleDefinition,
    DiagnosisResult,
    EvidenceBundle,
    Hypothesis,
    IntentCandidate,
    ProblemInput,
    SessionContext,
    TargetSelector,
)


def test_problem_input() -> None:
    inp = ProblemInput(description="WAN2 unstable")
    assert inp.description == "WAN2 unstable"
    assert inp.operator == "local"


def test_router_identity_fingerprint() -> None:
    r = RouterIdentity(
        identity="router1",
        serial_number="S1",
        board_name="hEX",
        version="7.0",
    )
    assert len(r.fingerprint) == 64
    r2 = RouterIdentity(
        identity="router1",
        serial_number="S1",
        board_name="hEX",
        version="7.0",
    )
    assert r.fingerprint == r2.fingerprint


def test_session_context() -> None:
    now = datetime.now()
    ctx = SessionContext(
        id="s1",
        problem_description="test",
        created_at=now,
        updated_at=now,
    )
    assert ctx.phase == FlowPhase.EXPLORE
    assert ctx.evidence.items == []


def test_action_plan_plan_hash() -> None:
    now = datetime.now()
    plan = ActionPlan(
        id="p1",
        session_id="s1",
        playbook_id="pb1",
        capsules=[],
        diagnosis_summary="test",
        risk_level=RiskLevel.LOW,
        target_router_fingerprint="abc123",
        created_at=now,
        expires_at=now + timedelta(minutes=10),
    )
    assert len(plan.plan_hash) == 64
    assert plan.plan_hash == plan.plan_hash


def test_approval_ticket_is_expired() -> None:
    past_created = datetime.now() - timedelta(minutes=11)
    past_expires = datetime.now() - timedelta(minutes=1)  # expired but > created_at
    future = datetime.now() + timedelta(minutes=10)
    ticket = ApprovalTicket(
        id="t1",
        plan_hash="h",
        router_fingerprint="f",
        created_at=past_created,
        expires_at=past_expires,
    )
    assert ticket.is_expired
    ticket2 = ApprovalTicket(
        id="t2",
        plan_hash="h",
        router_fingerprint="f",
        created_at=past_created,
        expires_at=future,
    )
    assert not ticket2.is_expired


def test_capsule_definition_validates_max_disconnect() -> None:
    with pytest.raises(ValueError, match="max_disconnect_seconds"):
        CapsuleDefinition(
            id="c1",
            summary="test",
            target_selector=TargetSelector(
                resource_path="/x",
                match_field="y",
                match_value="z",
            ),
            commands=[],
            post_checks=[],
            inverse_steps=[],
            connectivity_impact=ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT,
            max_disconnect_seconds=None,
        )
