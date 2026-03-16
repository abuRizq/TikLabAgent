"""Unit tests for DualWanRepairPlaybook and dual-WAN capsules."""

import pytest

from tiklab_agent.actions.mangle import AddMangleRule
from tiklab_agent.actions.route import UpdateRouteDistance
from tiklab_agent.actions.firewall import AddNatMasquerade
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import EvidenceBundle, EvidenceItem
from tiklab_agent.domain.enums import DiagnosisOutcome, EvidenceSource
from tiklab_agent.playbooks.dual_wan import DualWanRepairPlaybook
from datetime import datetime


@pytest.fixture
def dual_wan_playbook():
    return DualWanRepairPlaybook()


def test_add_mangle_rule_capsule():
    """AddMangleRule produces correct apply and inverse commands."""
    cap = AddMangleRule(
        "sess-123",
        chain="prerouting",
        action="mark-connection",
        matcher="new-connection-mark=wan1 passthrough=yes",
    )
    assert cap.id == "add_mangle_rule"
    assert cap.connectivity_impact() == ConnectivityImpact.NONE
    assert cap.risk_level() == RiskLevel.LOW

    apply_cmds = cap.apply()
    assert len(apply_cmds) == 1
    assert "chain=prerouting" in apply_cmds[0].command
    assert "action=mark-connection" in apply_cmds[0].command
    assert "new-connection-mark=wan1" in apply_cmds[0].command
    assert "tiklab:sess-123:add_mangle_rule" in apply_cmds[0].command

    inverse_cmds = cap.inverse()
    assert len(inverse_cmds) == 1
    assert "remove" in inverse_cmds[0].command
    assert "find comment=" in inverse_cmds[0].command


def test_update_route_distance_capsule():
    """UpdateRouteDistance produces correct apply and inverse."""
    cap = UpdateRouteDistance(
        "sess-123",
        route_selector='find gateway="10.0.0.1"',
        gateway="10.0.0.1",
        new_distance=5,
        original_distance=1,
    )
    assert cap.id == "update_route_distance"
    apply_cmds = cap.apply()
    assert "distance=5" in apply_cmds[0].command
    inverse_cmds = cap.inverse()
    assert "distance=1" in inverse_cmds[0].command


def test_add_nat_masquerade_capsule():
    """AddNatMasquerade produces correct apply and inverse."""
    cap = AddNatMasquerade("sess-123", out_interface="ether1")
    assert cap.id == "add_nat_masquerade"
    apply_cmds = cap.apply()
    assert "masquerade" in apply_cmds[0].command
    assert "ether1" in apply_cmds[0].command


def test_dual_wan_playbook_manifest(dual_wan_playbook):
    """DualWanRepairPlaybook has correct manifest."""
    m = dual_wan_playbook.manifest
    assert m.id == "dual_wan_repair"
    assert m.domain == "connectivity_continuity"
    assert "load_balancing_broken" in m.supported_intents
    assert "internet_unstable" in m.supported_intents


def test_dual_wan_playbook_supports_intent(dual_wan_playbook):
    """DualWanRepairPlaybook supports load_balancing_broken intent."""
    from tiklab_agent.domain.models import IntentCandidate

    intent = IntentCandidate(
        intent_type="load_balancing_broken",
        confidence=0.9,
        raw_input="load balancing broken",
        normalized_description="load balancing broken",
    )
    assert dual_wan_playbook.supports(intent)


@pytest.mark.asyncio
async def test_dual_wan_diagnose_mangle_gap(dual_wan_playbook):
    """Diagnose detects PCC mangle gap when WANs have unequal mangle rules."""
    from tiklab_agent.domain.models import SessionContext

    # Evidence: 2 default routes, only 1 PCC mangle rule
    mangle_raw = """chain=prerouting action=mark-connection new-connection-mark=wan1 passthrough=yes
"""
    route_raw = """dst-address=0.0.0.0/0 gateway=10.0.0.1 distance=1
dst-address=0.0.0.0/0 gateway=10.0.0.2 distance=1
"""
    nat_raw = """action=masquerade out-interface=ether1
action=masquerade out-interface=ether2
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.TELEMETRY,
                topic="mangle_rules",
                raw_output=mangle_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.TELEMETRY,
                topic="route_table",
                raw_output=route_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
            EvidenceItem(
                id="3",
                source=EvidenceSource.TELEMETRY,
                topic="nat_rules",
                raw_output=nat_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
        ],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="load balancing broken",
        evidence=bundle,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    result = await dual_wan_playbook.diagnose(ctx)
    assert result.outcome in ("plan_ready", "advisory_only")
    assert len(result.hypotheses) >= 1
    hypothesis_ids = [h.id for h in result.hypotheses]
    assert "pcc_mangle_gap" in hypothesis_ids or "route_distance_conflict" in hypothesis_ids


@pytest.mark.asyncio
async def test_dual_wan_build_plan(dual_wan_playbook):
    """Build plan produces AddMangleRule capsule for mangle gap."""
    from tiklab_agent.domain.identity import RouterIdentity
    from tiklab_agent.domain.models import SessionContext, DiagnosisResult, Hypothesis

    mangle_raw = ""
    route_raw = """dst-address=0.0.0.0/0 gateway=10.0.0.1 distance=1
dst-address=0.0.0.0/0 gateway=10.0.0.2 distance=1
"""
    nat_raw = ""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.TELEMETRY,
                topic="mangle_rules",
                raw_output=mangle_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.TELEMETRY,
                topic="route_table",
                raw_output=route_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
            EvidenceItem(
                id="3",
                source=EvidenceSource.TELEMETRY,
                topic="nat_rules",
                raw_output=nat_raw,
                collected_at=datetime.now(),
                collection_method="telemetry",
            ),
        ],
    )

    h = Hypothesis(
        id="pcc_mangle_gap",
        description="PCC mangle gap",
        confidence_score=0.9,
        severity="high",
        evidence_refs=[],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="load balancing broken",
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
            matched_playbook_id="dual_wan_repair",
        ),
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    plan = await dual_wan_playbook.build_plan(ctx)
    assert plan.playbook_id == "dual_wan_repair"
    assert len(plan.capsules) >= 1
    assert any(c.id == "add_mangle_rule" for c in plan.capsules)
