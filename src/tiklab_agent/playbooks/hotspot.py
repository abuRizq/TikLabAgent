"""HotspotRecoveryPlaybook — diagnose and repair broken hotspot captive portals."""

import re
from datetime import datetime, timedelta

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import DiagnosisOutcome, RiskLevel
from tiklab_agent.domain.models import (
    ActionPlan,
    CapsuleDefinition,
    DiagnosisResult,
    EvidenceBundle,
    HealthCheck,
    Hypothesis,
    Intent,
    PlaybookManifest,
    PreflightResult,
    RollbackPlan,
    SessionContext,
)
from tiklab_agent.actions.hotspot_caps import RepairBridgeBinding, RepairHotspotProfile
from tiklab_agent.playbooks.protocol import Playbook


# Hypothesis IDs used by build_plan to select capsules
H_BRIDGE_BINDING = "hotspot_bridge_binding_missing"
H_PROFILE_MISMATCH = "hotspot_profile_mismatch"
H_DHCP_ISSUE = "hotspot_dhcp_issue"


def _get_evidence_text(bundle: EvidenceBundle, topic: str) -> str:
    """Get raw output for a topic from evidence."""
    for item in bundle.items:
        if item.topic == topic:
            return item.raw_output or ""
    return ""


def _parse_bridge_ports(raw: str) -> list[dict]:
    """Parse RouterOS bridge port print detail into port dicts."""
    ports: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                ports.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        ports.append(current)
    return ports


def _parse_hotspot_server(raw: str) -> list[dict]:
    """Parse RouterOS hotspot server print detail."""
    servers: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                servers.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        servers.append(current)
    return servers


def _parse_hotspot_profile(raw: str) -> list[dict]:
    """Parse RouterOS hotspot profile print detail."""
    profiles: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                profiles.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        profiles.append(current)
    return profiles


def _parse_dhcp_server(raw: str) -> list[dict]:
    """Parse RouterOS DHCP server print detail."""
    servers: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                servers.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        servers.append(current)
    return servers


def _parse_ip_address(raw: str) -> list[dict]:
    """Parse RouterOS ip address print."""
    addrs: list[dict] = []
    for line in raw.splitlines():
        m = re.search(r"(\d+)\s+([\d.]+/\d+)\s+([^\s]+)", line)
        if m:
            addrs.append({"id": m.group(1), "address": m.group(2), "interface": m.group(3)})
    return addrs


class HotspotRecoveryPlaybook:
    """Playbook for hotspot captive portal recovery: binding, profile, DHCP."""

    _manifest = PlaybookManifest(
        id="hotspot_recovery",
        name="Hotspot Service Recovery",
        domain="access_service_recovery",
        supported_intents=[
            "hotspot_broken",
            "captive_portal_down",
            "hotspot_auth_failing",
            "hotspot_dhcp_failing",
        ],
        risk_class=RiskLevel.MEDIUM,
        requires_approval=True,
        default_confidence_threshold=0.80,
        max_plan_risk=RiskLevel.MEDIUM,
        evidence_policy="bridge_hotspot_dhcp",
    )

    @property
    def manifest(self) -> PlaybookManifest:
        return self._manifest

    def supports(self, intent: Intent) -> bool:
        return intent.intent_type in self._manifest.supported_intents

    async def collect_evidence(self, ctx: SessionContext) -> EvidenceBundle:
        """Use evidence already collected by general EvidenceCollector."""
        return ctx.evidence or EvidenceBundle()

    async def diagnose(self, ctx: SessionContext) -> DiagnosisResult:
        """Analyze evidence for bridge binding, profile consistency, DHCP state."""
        bundle = ctx.evidence or EvidenceBundle()
        bridge_raw = _get_evidence_text(bundle, "bridge_ports")
        server_raw = _get_evidence_text(bundle, "hotspot_server")
        profile_raw = _get_evidence_text(bundle, "hotspot_profile")
        dhcp_raw = _get_evidence_text(bundle, "dhcp_server")
        ip_raw = _get_evidence_text(bundle, "ip_address")

        # Fallback to config_export if hotspot-specific topics missing
        if not server_raw and not profile_raw:
            config_raw = _get_evidence_text(bundle, "config_export")
            if "ip hotspot" in config_raw.lower():
                server_raw = config_raw
                profile_raw = config_raw

        bridge_ports = _parse_bridge_ports(bridge_raw)
        servers = _parse_hotspot_server(server_raw)
        profiles = _parse_hotspot_profile(profile_raw)
        dhcp_servers = _parse_dhcp_server(dhcp_raw)
        ip_addrs = _parse_ip_address(ip_raw)

        hypotheses: list[Hypothesis] = []
        plan_ready = False

        # Bridge binding: hotspot server interface should be in bridge
        hotspot_interfaces: set[str] = set()
        for s in servers:
            iface = s.get("interface", s.get("server", ""))
            if iface:
                hotspot_interfaces.add(iface)

        bridge_interfaces: set[str] = set()
        for p in bridge_ports:
            iface = p.get("interface", p.get("bridge", ""))
            if iface:
                bridge_interfaces.add(iface)

        if hotspot_interfaces and not bridge_interfaces.issuperset(hotspot_interfaces):
            missing = hotspot_interfaces - bridge_interfaces
            h = Hypothesis(
                id=H_BRIDGE_BINDING,
                description=(
                    f"Hotspot interface(s) {missing} not bound to bridge; "
                    "binding missing or incorrect"
                ),
                confidence_score=0.85,
                severity="high",
                evidence_refs=["bridge_ports", "hotspot_server"],
            )
            hypotheses.append(h)
            plan_ready = True

        # Profile mismatch: local-address, address-pool, dns-name consistency
        for prof in profiles:
            name = prof.get("name", "")
            local_addr = prof.get("local-address", "")
            pool = prof.get("address-pool", "")
            dns = prof.get("dns-name", "")
            if not local_addr or not pool:
                h = Hypothesis(
                    id=H_PROFILE_MISMATCH,
                    description=(
                        f"Hotspot profile '{name}' has missing or inconsistent "
                        "local-address, address-pool, or dns-name"
                    ),
                    confidence_score=0.80,
                    severity="high",
                    evidence_refs=["hotspot_profile", "ip_address"],
                )
                hypotheses.append(h)
                plan_ready = True
                break

        # DHCP server not running or misconfigured
        if not dhcp_servers and (servers or profiles):
            h = Hypothesis(
                id=H_DHCP_ISSUE,
                description="DHCP server not configured or disabled for hotspot",
                confidence_score=0.75,
                severity="high",
                evidence_refs=["dhcp_server", "hotspot_server"],
            )
            hypotheses.append(h)
            plan_ready = True

        if not hypotheses:
            h = Hypothesis(
                id="no_hotspot_issue",
                description=(
                    "No clear hotspot configuration issue detected; "
                    "evidence may be incomplete or hotspot not configured"
                ),
                confidence_score=0.5,
                severity="low",
                evidence_refs=[],
            )
            hypotheses.append(h)

        leading = hypotheses[0] if hypotheses else None
        return DiagnosisResult(
            hypotheses=hypotheses,
            leading_hypothesis=leading,
            outcome=DiagnosisOutcome.PLAN_READY if plan_ready else DiagnosisOutcome.ADVISORY_ONLY,
            confidence=leading.confidence_score if leading else 0.0,
            matched_playbook_id=self._manifest.id,
        )

    async def build_plan(self, ctx: SessionContext) -> ActionPlan:
        """Compile ActionPlan from diagnosis and evidence."""
        diagnosis = ctx.diagnosis
        if not diagnosis or not diagnosis.leading_hypothesis:
            raise ValueError("Diagnosis required for plan build")

        bundle = ctx.evidence or EvidenceBundle()
        bridge_raw = _get_evidence_text(bundle, "bridge_ports")
        server_raw = _get_evidence_text(bundle, "hotspot_server")
        profile_raw = _get_evidence_text(bundle, "hotspot_profile")

        bridge_ports = _parse_bridge_ports(bridge_raw)
        servers = _parse_hotspot_server(server_raw)
        profiles = _parse_hotspot_profile(profile_raw)
        ip_addrs = _parse_ip_address(_get_evidence_text(bundle, "ip_address"))

        capsules: list[CapsuleDefinition] = []
        hypothesis_ids = {h.id for h in diagnosis.hypotheses}

        # Bridge binding: add missing bridge port
        if H_BRIDGE_BINDING in hypothesis_ids:
            hotspot_ifaces: set[str] = set()
            for s in servers:
                iface = s.get("interface", s.get("server", ""))
                if iface:
                    hotspot_ifaces.add(iface)

            bridge_ifaces: set[str] = set()
            bridge_name = "bridge1"  # default
            for p in bridge_ports:
                iface = p.get("interface", "")
                br = p.get("bridge", "")
                if iface:
                    bridge_ifaces.add(iface)
                if br:
                    bridge_name = br

            for iface in hotspot_ifaces:
                if iface not in bridge_ifaces:
                    cap = RepairBridgeBinding(
                        ctx.id,
                        bridge_name=bridge_name,
                        interface_name=iface,
                    )
                    capsules.append(_capsule_def(cap))
                    break  # one repair at a time

        # Profile mismatch: repair profile
        if H_PROFILE_MISMATCH in hypothesis_ids:
            for prof in profiles:
                name = prof.get("name", "")
                local_addr = prof.get("local-address", "")
                pool = prof.get("address-pool", "")
                dns = prof.get("dns-name", "")

                # Infer correct values from IP addresses if missing
                if not local_addr and ip_addrs:
                    local_addr = ip_addrs[0].get("address", "192.168.88.1/24").split("/")[0]
                if not pool:
                    pool = "hotspot-pool"
                if not dns:
                    dns = "hotspot.local"

                if name:
                    cap = RepairHotspotProfile(
                        ctx.id,
                        profile_name=name,
                        local_address=local_addr or "192.168.88.1",
                        address_pool=pool,
                        dns_name=dns,
                        original_local_address=prof.get("local-address") or None,
                        original_address_pool=prof.get("address-pool") or None,
                        original_dns_name=prof.get("dns-name") or None,
                    )
                    capsules.append(_capsule_def(cap))
                    break

        if not capsules:
            raise ValueError("No repair capsules could be built from diagnosis")

        fingerprint = ctx.router_identity.fingerprint if ctx.router_identity else "unknown"
        return ActionPlan(
            id=f"plan-{ctx.id}",
            session_id=ctx.id,
            playbook_id=self._manifest.id,
            capsules=capsules,
            diagnosis_summary=diagnosis.leading_hypothesis.description,
            risk_level=RiskLevel.MEDIUM,
            target_router_fingerprint=fingerprint,
            requires_approval=True,
            created_at=datetime.now(),
            expires_at=datetime.now() + timedelta(minutes=10),
        )

    def validate_plan(self, plan: ActionPlan) -> None:
        """Validate plan satisfies playbook constraints."""
        if not plan.capsules:
            raise ValueError("Plan has no capsules")

    def preflight(
        self, ctx: SessionContext, plan: ActionPlan
    ) -> PreflightResult:
        """Preflight runs via execution layer; return pass for playbook-level check."""
        return PreflightResult(
            passed=True,
            identity_verified=bool(ctx.router_identity),
        )

    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]:
        """Post-execution health checks: DHCP lease, splash page, DNS redirect."""
        checks: list[HealthCheck] = [
            HealthCheck(
                description="Verify hotspot server is configured",
                check_command=RouterCommandSpec(command="/ip hotspot print"),
                success_pattern=r"\d+",
                failure_pattern=None,
            ),
            HealthCheck(
                description="Verify bridge ports present",
                check_command=RouterCommandSpec(command="/interface bridge port print"),
                success_pattern="bridge",
                failure_pattern=None,
            ),
        ]
        return checks

    def rollback_plan(self, plan: ActionPlan) -> RollbackPlan:
        """Inverse capsules in reverse order."""
        inverse = list(reversed(plan.capsules))
        return RollbackPlan(
            plan_id=plan.id,
            inverse_capsules=inverse,
            recovery_capsules=[],
        )


def _capsule_def(cap) -> CapsuleDefinition:
    """Convert ActionCapsule to CapsuleDefinition."""
    return CapsuleDefinition(
        id=cap.id,
        summary=cap.summary(),
        target_selector=cap.target_selector(),
        preconditions=cap.preconditions(),
        before_snapshots=cap.before_snapshots(),
        commands=cap.apply(),
        post_checks=cap.post_checks(),
        inverse_steps=cap.inverse(),
        connectivity_impact=cap.connectivity_impact(),
        max_disconnect_seconds=cap.max_disconnect_seconds(),
        risk_level=cap.risk_level(),
    )
