"""Unit tests for HotspotRecoveryPlaybook and hotspot capsules."""

import pytest
from datetime import datetime

from tiklab_agent.actions.hotspot_caps import RepairBridgeBinding, RepairHotspotProfile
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
from tiklab_agent.playbooks.hotspot import HotspotRecoveryPlaybook


@pytest.fixture
def hotspot_playbook():
    return HotspotRecoveryPlaybook()


def test_repair_hotspot_profile_capsule():
    """RepairHotspotProfile produces correct apply and inverse commands."""
    cap = RepairHotspotProfile(
        "sess-123",
        profile_name="default",
        local_address="192.168.88.1",
        address_pool="hotspot-pool",
        dns_name="hotspot.local",
        original_local_address="192.168.88.2",
        original_address_pool="old-pool",
        original_dns_name="old.local",
    )
    assert cap.id == "repair_hotspot_profile"
    assert cap.connectivity_impact() == ConnectivityImpact.NONE
    assert cap.risk_level() == RiskLevel.MEDIUM

    apply_cmds = cap.apply()
    assert len(apply_cmds) == 1
    assert "local-address=192.168.88.1" in apply_cmds[0].command
    assert "address-pool=hotspot-pool" in apply_cmds[0].command
    assert "default" in apply_cmds[0].command

    inverse_cmds = cap.inverse()
    assert len(inverse_cmds) == 1
    assert "local-address=192.168.88.2" in inverse_cmds[0].command
    assert "address-pool=old-pool" in inverse_cmds[0].command


def test_repair_bridge_binding_capsule():
    """RepairBridgeBinding produces correct apply and inverse with expected_transient_disconnect."""
    cap = RepairBridgeBinding(
        "sess-123",
        bridge_name="bridge1",
        interface_name="ether2",
    )
    assert cap.id == "repair_bridge_binding"
    assert cap.connectivity_impact() == ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT
    assert cap.max_disconnect_seconds() == 15
    assert cap.risk_level() == RiskLevel.MEDIUM

    apply_cmds = cap.apply()
    assert len(apply_cmds) == 1
    assert "bridge" in apply_cmds[0].command and "bridge1" in apply_cmds[0].command
    assert "ether2" in apply_cmds[0].command
    assert "tiklab:sess-123:repair_bridge_binding" in apply_cmds[0].command

    inverse_cmds = cap.inverse()
    assert len(inverse_cmds) == 1
    assert "remove" in inverse_cmds[0].command
    assert "find comment=" in inverse_cmds[0].command


def test_hotspot_playbook_manifest(hotspot_playbook):
    """HotspotRecoveryPlaybook has correct manifest."""
    m = hotspot_playbook.manifest
    assert m.id == "hotspot_recovery"
    assert m.domain == "access_service_recovery"
    assert "hotspot_broken" in m.supported_intents
    assert "captive_portal_down" in m.supported_intents
    assert "hotspot_auth_failing" in m.supported_intents
    assert "hotspot_dhcp_failing" in m.supported_intents


def test_hotspot_playbook_supports_intent(hotspot_playbook):
    """HotspotRecoveryPlaybook supports hotspot_broken intent."""
    intent = IntentCandidate(
        intent_type="hotspot_broken",
        confidence=0.9,
        raw_input="hotspot not working",
        normalized_description="hotspot not working",
    )
    assert hotspot_playbook.supports(intent)


@pytest.mark.asyncio
async def test_hotspot_diagnose_bridge_binding_missing(hotspot_playbook):
    """Diagnose detects bridge binding missing when hotspot interface not in bridge."""
    # Evidence: hotspot server on ether2, but ether2 not in bridge ports
    bridge_raw = """bridge=bridge1 interface=ether1
"""
    server_raw = """interface=ether2 server=hotspot1
"""
    profile_raw = """name=default local-address=192.168.88.1 address-pool=hotspot-pool
"""
    dhcp_raw = """name=dhcp1 interface=ether2
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="bridge_ports",
                raw_output=bridge_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="hotspot_server",
                raw_output=server_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="3",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="hotspot_profile",
                raw_output=profile_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="4",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="dhcp_server",
                raw_output=dhcp_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
        ],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="hotspot not working",
        evidence=bundle,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    result = await hotspot_playbook.diagnose(ctx)
    assert result.outcome in ("plan_ready", "advisory_only")
    assert len(result.hypotheses) >= 1
    hypothesis_ids = [h.id for h in result.hypotheses]
    assert "hotspot_bridge_binding_missing" in hypothesis_ids


@pytest.mark.asyncio
async def test_hotspot_build_plan_bridge_binding(hotspot_playbook):
    """Build plan produces RepairBridgeBinding capsule for binding gap."""
    bridge_raw = """bridge=bridge1 interface=ether1
"""
    server_raw = """interface=ether2 server=hotspot1
"""
    profile_raw = """name=default local-address=192.168.88.1 address-pool=hotspot-pool
"""

    bundle = EvidenceBundle(
        items=[
            EvidenceItem(
                id="1",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="bridge_ports",
                raw_output=bridge_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="2",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="hotspot_server",
                raw_output=server_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="3",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="hotspot_profile",
                raw_output=profile_raw,
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
            EvidenceItem(
                id="4",
                source=EvidenceSource.COMMAND_OUTPUT,
                topic="ip_address",
                raw_output="",
                collected_at=datetime.now(),
                collection_method="hotspot_evidence",
            ),
        ],
    )

    h = Hypothesis(
        id="hotspot_bridge_binding_missing",
        description="Hotspot interface ether2 not bound to bridge",
        confidence_score=0.9,
        severity="high",
        evidence_refs=[],
    )

    ctx = SessionContext(
        id="test-session",
        problem_description="hotspot not working",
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
            matched_playbook_id="hotspot_recovery",
        ),
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )

    plan = await hotspot_playbook.build_plan(ctx)
    assert plan.playbook_id == "hotspot_recovery"
    assert len(plan.capsules) >= 1
    assert any(c.id == "repair_bridge_binding" for c in plan.capsules)
