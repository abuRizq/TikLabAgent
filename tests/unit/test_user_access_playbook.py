"""Unit tests for UserAccessRepairPlaybook and AssignExistingUserToGroup capsule."""

import pytest
from datetime import datetime

from tiklab_agent.actions.user_caps import AssignExistingUserToGroup
from tiklab_agent.domain.enums import ConnectivityImpact, DiagnosisOutcome, EvidenceSource, RiskLevel
from tiklab_agent.domain.models import (
    DiagnosisResult,
    EvidenceBundle,
    EvidenceItem,
    Hypothesis,
    IntentCandidate,
    SessionContext,
)
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.playbooks.user_access import UserAccessRepairPlaybook


@pytest.fixture
def user_access_playbook():
    return UserAccessRepairPlaybook()


def test_assign_existing_user_to_group_capsule():
    """AssignExistingUserToGroup produces correct apply and inverse commands."""
    cap = AssignExistingUserToGroup(
        "sess-123",
        username="operator",
        target_group="full",
        original_group="read",
    )
    assert cap.id == "assign_existing_user_to_group"
    assert cap.connectivity_impact() == ConnectivityImpact.NONE
    assert cap.risk_level() == RiskLevel.MEDIUM

    apply_cmds = cap.apply()
    assert len(apply_cmds) == 1
    assert "operator" in apply_cmds[0].command
    assert "full" in apply_cmds[0].command

    inverse_cmds = cap.inverse()
    assert len(inverse_cmds) == 1
    assert "operator" in inverse_cmds[0].command
    assert "read" in inverse_cmds[0].command


def test_assign_existing_user_to_group_lockout_precondition():
    """Capsule adds lockout precondition when demoting from full."""
    cap = AssignExistingUserToGroup(
        "sess-123",
        username="admin",
        target_group="read",
        original_group="full",
    )
    preconds = cap.preconditions()
    assert len(preconds) == 1
    assert "Lockout guard" in preconds[0].description
    assert "full" in preconds[0].check_command.command


def test_assign_existing_user_to_group_no_lockout_precondition():
    """Capsule has no lockout precondition when upgrading (not from full)."""
    cap = AssignExistingUserToGroup(
        "sess-123",
        username="operator",
        target_group="full",
        original_group="read",
    )
    preconds = cap.preconditions()
    assert len(preconds) == 0


def test_user_access_playbook_manifest(user_access_playbook):
    """UserAccessRepairPlaybook has correct manifest."""
    m = user_access_playbook.manifest
    assert m.id == "user_access_repair"
    assert m.domain == "administrative_control_safety"
    assert "access_denied" in m.supported_intents
    assert "user_locked_out" in m.supported_intents
    assert "wrong_permissions" in m.supported_intents
    assert "group_mismatch" in m.supported_intents


def test_user_access_playbook_supports_intent(user_access_playbook):
    """UserAccessRepairPlaybook supports group_mismatch intent."""
    intent = IntentCandidate(
        intent_type="group_mismatch",
        confidence=0.9,
        raw_input="operator can't access firewall rules",
        normalized_description="operator can't access firewall rules",
    )
    assert user_access_playbook.supports(intent)


@pytest.mark.asyncio
async def test_user_access_diagnose_group_mismatch(user_access_playbook):
    """Diagnose detects group mismatch when user is in read not full."""
    user_raw = """name="operator" group=read address=192.168.88.1
name="admin" group=full address=
"""
    group_raw = """name=read policy=read
name=full policy=full
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_list",
                raw_output=user_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_group",
                raw_output=group_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
        ],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="operator can't access firewall rules",
        evidence=bundle,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    result = await user_access_playbook.diagnose(ctx)
    assert result.outcome in ("plan_ready", "advisory_only")
    assert len(result.hypotheses) >= 1
    hypothesis_ids = [h.id for h in result.hypotheses]
    assert "user_group_mismatch" in hypothesis_ids


@pytest.mark.asyncio
async def test_user_access_build_plan(user_access_playbook):
    """Build plan produces AssignExistingUserToGroup capsule for group mismatch."""
    user_raw = """name="operator" group=read address=192.168.88.1
name="admin" group=full address=
"""
    group_raw = """name=read policy=read
name=full policy=full
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_list",
                raw_output=user_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_group",
                raw_output=group_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
        ],
    )

    h = Hypothesis(
        id="user_group_mismatch",
        description="User operator is in group read; may need reassignment to full",
        confidence_score=0.9,
        severity="high",
        evidence_refs=["user_list", "user_group"],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="operator can't access firewall rules",
        evidence=bundle,
        router_identity=RouterIdentity(
            identity="test",
            serial_number="x",
            board_name="y",
            version="7.0",
        ),
        diagnosis=DiagnosisResult(
            hypotheses=[h],
            leading_hypothesis=h,
            outcome=DiagnosisOutcome.PLAN_READY,
            confidence=0.9,
            matched_playbook_id="user_access_repair",
        ),
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    plan = await user_access_playbook.build_plan(ctx)
    assert plan.playbook_id == "user_access_repair"
    assert len(plan.capsules) >= 1
    assert any(c.id == "assign_existing_user_to_group" for c in plan.capsules)


@pytest.mark.asyncio
async def test_user_access_build_plan_blocks_on_lockout_risk(user_access_playbook):
    """Build plan raises when lockout risk (only full admin would be demoted)."""
    # Only one user (admin) in full - demoting would lock everyone out
    user_raw = """name="admin" group=full address=
"""
    group_raw = """name=full policy=full
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_list",
                raw_output=user_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="user_group",
                raw_output=group_raw,
                collected_at=datetime.now(),
                collection_method="user_access_evidence",
            ),
        ],
    )

    # Lockout risk hypothesis - playbook should not build plan
    h_lockout = Hypothesis(
        id="lockout_risk",
        description="Lockout risk: admin is the only full-access admin",
        confidence_score=1.0,
        severity="critical",
        evidence_refs=["user_list", "user_group"],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="fix admin group",
        evidence=bundle,
        router_identity=RouterIdentity(
            identity="test",
            serial_number="x",
            board_name="y",
            version="7.0",
        ),
        diagnosis=DiagnosisResult(
            hypotheses=[h_lockout],
            leading_hypothesis=h_lockout,
            outcome=DiagnosisOutcome.ADVISORY_ONLY,
            confidence=1.0,
            matched_playbook_id="user_access_repair",
        ),
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    with pytest.raises(ValueError, match="Lockout risk"):
        await user_access_playbook.build_plan(ctx)
