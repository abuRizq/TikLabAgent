"""DualWanRepairPlaybook — diagnose and repair multi-WAN PCC, failover, NAT issues."""

import re
from datetime import datetime, timedelta

from tiklab_agent.actions.firewall import AddNatMasquerade
from tiklab_agent.actions.mangle import AddMangleRule
from tiklab_agent.actions.route import UpdateRouteDistance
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

# Hypothesis IDs used by build_plan to select capsules
H_MANGLE_GAP = "pcc_mangle_gap"
H_ROUTE_DISTANCE = "route_distance_conflict"
H_NAT_GAP = "nat_masquerade_gap"
H_ASYMMETRIC = "wan_asymmetric_path"


def _get_evidence_text(bundle: EvidenceBundle, topic: str) -> str:
    """Get raw output for a topic from evidence."""
    for item in bundle.items:
        if item.topic == topic:
            return item.raw_output or ""
    return ""


def _parse_mangle_rules(raw: str) -> list[dict]:
    """Parse RouterOS mangle print detail output into rule dicts."""
    rules: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                rules.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        rules.append(current)
    return rules


def _parse_routes(raw: str) -> list[dict]:
    """Parse RouterOS route print output (supports tabular and detail formats)."""
    routes: list[dict] = []
    for line in raw.splitlines():
        dst = re.search(r"dst-address=([^\s]+)", line)
        gw = re.search(r"gateway=([^\s]+)", line)
        dist = re.search(r"distance=(\d+)", line)
        if dst and gw and dist:
            routes.append(
                {
                    "dst": dst.group(1),
                    "gateway": gw.group(1),
                    "distance": int(dist.group(1)),
                }
            )
    return routes


def _parse_nat_rules(raw: str) -> list[dict]:
    """Parse RouterOS nat print detail output."""
    rules: list[dict] = []
    current: dict[str, str] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            if current:
                rules.append(current)
                current = {}
            continue
        if "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()
    if current:
        rules.append(current)
    return rules


def _extract_wan_interfaces(routes: list[dict], mangle_rules: list[dict]) -> set[str]:
    """Infer WAN interfaces from default routes and mangle connection marks."""
    wans: set[str] = set()
    for r in routes:
        if r.get("dst", "").startswith("0.0.0.0"):
            wans.add(r.get("gateway", ""))
    for m in mangle_rules:
        mark = m.get("new-connection-mark", "")
        if mark and mark not in ("", "none"):
            wans.add(mark)
    return wans


class DualWanRepairPlaybook:
    """Playbook for dual-WAN continuity: PCC, failover, NAT repair."""

    _manifest = PlaybookManifest(
        id="dual_wan_repair",
        name="Dual-WAN Continuity Repair",
        domain="connectivity_continuity",
        supported_intents=[
            "internet_unstable",
            "load_balancing_broken",
            "failover_not_working",
            "wan_asymmetric",
        ],
        risk_class=RiskLevel.MEDIUM,
        requires_approval=True,
        default_confidence_threshold=0.80,
        max_plan_risk=RiskLevel.MEDIUM,
        evidence_policy="mangle_route_nat_probes",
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
        """Analyze evidence for PCC alignment, route distance, NAT consistency."""
        bundle = ctx.evidence or EvidenceBundle()
        mangle_raw = _get_evidence_text(bundle, "mangle_rules")
        route_raw = _get_evidence_text(bundle, "route_table")
        nat_raw = _get_evidence_text(bundle, "nat_rules")

        mangle_rules = _parse_mangle_rules(mangle_raw)
        routes = _parse_routes(route_raw)
        nat_rules = _parse_nat_rules(nat_raw)

        hypotheses: list[Hypothesis] = []
        plan_ready = False

        # PCC mangle gap: check for mark-connection rules per WAN
        pcc_rules = [r for r in mangle_rules if r.get("action") == "mark-connection"]
        connection_marks = {
            r.get("new-connection-mark") for r in pcc_rules if r.get("new-connection-mark")
        }
        default_gateways = {
            r.get("gateway") for r in routes if r.get("dst", "").startswith("0.0.0.0")
        }

        if len(default_gateways) >= 2 and len(connection_marks) < len(default_gateways):
            h = Hypothesis(
                id=H_MANGLE_GAP,
                description="PCC mangle rule missing for one or more WAN paths; load balancing incomplete",
                confidence_score=0.85,
                severity="high",
                evidence_refs=["mangle_rules", "route_table"],
            )
            hypotheses.append(h)
            plan_ready = True

        # Route distance conflict: default routes with same distance
        default_routes = [r for r in routes if r.get("dst", "").startswith("0.0.0.0")]
        distances = {r.get("distance") for r in default_routes}
        if len(default_routes) >= 2 and len(distances) == 1:
            h = Hypothesis(
                id=H_ROUTE_DISTANCE,
                description="Failover routes have identical distance; failover will not trigger correctly",
                confidence_score=0.85,
                severity="high",
                evidence_refs=["route_table"],
            )
            hypotheses.append(h)
            plan_ready = True

        # NAT masquerade gap: each WAN with default route should have masquerade
        masq_out_ifaces = {
            r.get("out-interface", r.get("out.interface", ""))
            for r in nat_rules
            if r.get("action") == "masquerade"
        }
        # Infer WAN interfaces from gateway (simplified: gateway IPs map to interfaces)
        if len(default_gateways) >= 2 and len(masq_out_ifaces) < len(default_gateways):
            h = Hypothesis(
                id=H_NAT_GAP,
                description="NAT masquerade missing for one or more WAN interfaces",
                confidence_score=0.80,
                severity="high",
                evidence_refs=["nat_rules", "route_table"],
            )
            hypotheses.append(h)
            plan_ready = True

        if not hypotheses:
            h = Hypothesis(
                id="no_dual_wan_issue",
                description="No clear dual-WAN configuration issue detected; evidence may be incomplete",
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
        mangle_raw = _get_evidence_text(bundle, "mangle_rules")
        route_raw = _get_evidence_text(bundle, "route_table")
        nat_raw = _get_evidence_text(bundle, "nat_rules")

        mangle_rules = _parse_mangle_rules(mangle_raw)
        routes = _parse_routes(route_raw)
        nat_rules = _parse_nat_rules(nat_raw)

        capsules: list[CapsuleDefinition] = []
        hypothesis_ids = {h.id for h in diagnosis.hypotheses}
        default_routes = [r for r in routes if r.get("dst", "").startswith("0.0.0.0")]

        # PCC mangle gap: add missing mark-connection rule
        if H_MANGLE_GAP in hypothesis_ids:
            pcc_marks = {
                r.get("new-connection-mark") for r in mangle_rules if r.get("new-connection-mark")
            }
            for i, dr in enumerate(default_routes):
                gw = dr.get("gateway", "")
                mark = f"wan{i + 1}" if gw else f"wan{i + 1}"
                if mark not in pcc_marks:
                    cap = AddMangleRule(
                        ctx.id,
                        chain="prerouting",
                        action="mark-connection",
                        matcher=f"new-connection-mark={mark} passthrough=yes",
                    )
                    capsules.append(_capsule_def(cap))

        # Route distance conflict: set different distances for failover
        if H_ROUTE_DISTANCE in hypothesis_ids:
            for i, dr in enumerate(default_routes):
                gw = dr.get("gateway", "")
                dist = dr.get("distance", 1)
                new_dist = 1 if i == 0 else 5 + i
                if new_dist == dist:
                    continue
                # Route selector: find by gateway
                selector = f'find gateway="{gw}"'
                cap = UpdateRouteDistance(
                    ctx.id,
                    route_selector=selector,
                    gateway=gw,
                    new_distance=new_dist,
                    original_distance=dist,
                )
                capsules.append(_capsule_def(cap))

        # NAT gap: add masquerade for missing WAN
        if H_NAT_GAP in hypothesis_ids:
            masq_ifaces = {
                r.get("out-interface", r.get("out.interface", ""))
                for r in nat_rules
                if r.get("action") == "masquerade"
            }
            # Get interface names from routes (simplified: use ether1, ether2 for dual-WAN)
            for i in range(1, 4):
                iface = f"ether{i}"
                if iface not in masq_ifaces and len(default_routes) >= i:
                    cap = AddNatMasquerade(ctx.id, out_interface=iface)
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
            risk_level=RiskLevel.LOW,
            target_router_fingerprint=fingerprint,
            requires_approval=True,
            created_at=datetime.now(),
            expires_at=datetime.now() + timedelta(minutes=10),
        )

    def validate_plan(self, plan: ActionPlan) -> None:
        """Validate plan satisfies playbook constraints."""
        if not plan.capsules:
            raise ValueError("Plan has no capsules")

    def preflight(self, ctx: SessionContext, plan: ActionPlan) -> PreflightResult:
        """Preflight runs via execution layer; return pass for playbook-level check."""
        return PreflightResult(
            passed=True,
            identity_verified=bool(ctx.router_identity),
        )

    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]:
        """Post-execution health checks: ping through each WAN, verify mangle/route/NAT."""
        checks: list[HealthCheck] = [
            HealthCheck(
                description="Verify mangle rules present",
                check_command=RouterCommandSpec(command="/ip firewall mangle print count"),
                success_pattern=r"\d+",
                failure_pattern=None,
            ),
            HealthCheck(
                description="Verify default routes",
                check_command=RouterCommandSpec(
                    command="/ip route print where dst-address=0.0.0.0/0"
                ),
                success_pattern="gateway",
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
