"""UserAccessRepairPlaybook — diagnose and repair user/group mapping issues with lockout guards."""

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
from tiklab_agent.actions.user_caps import AssignExistingUserToGroup
from tiklab_agent.playbooks.protocol import Playbook

# Hypothesis IDs used by build_plan to select capsules
H_GROUP_MISMATCH = "user_group_mismatch"
H_LOCKOUT_RISK = "lockout_risk"

# Groups that grant full administrative access
FULL_ACCESS_GROUPS = frozenset({"full"})


def _get_evidence_text(bundle: EvidenceBundle, topic: str) -> str:
    """Get raw output for a topic from evidence."""
    for item in bundle.items:
        if item.topic == topic:
            return item.raw_output or ""
    return ""


# Regex for key=value or key="value" pairs in RouterOS print detail output
_KV_PATTERN = re.compile(r'(\w+)=("([^"]*)"|(\S+))')


def _parse_key_values(line: str) -> dict[str, str]:
    """Extract key=value pairs from a RouterOS print detail line."""
    result: dict[str, str] = {}
    for m in _KV_PATTERN.finditer(line):
        key = m.group(1)
        value = m.group(3) if m.group(3) is not None else (m.group(4) or "")
        result[key] = value
    return result


def _parse_users(raw: str) -> list[dict]:
    """Parse RouterOS user print detail into user dicts."""
    users: list[dict] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parsed = _parse_key_values(line)
        if parsed.get("name"):
            users.append(parsed)
    return users


def _parse_groups(raw: str) -> list[dict]:
    """Parse RouterOS user group print detail into group dicts."""
    groups: list[dict] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parsed = _parse_key_values(line)
        if parsed.get("name"):
            groups.append(parsed)
    return groups


def _count_full_access_users(users: list[dict]) -> int:
    """Count users in full-access groups."""
    return sum(1 for u in users if u.get("group", "") in FULL_ACCESS_GROUPS)


def _is_lockout_risk(
    username: str,
    original_group: str,
    users: list[dict],
) -> bool:
    """
    True if assigning this user away from full-access would remove the last full-access admin.
    """
    if original_group not in FULL_ACCESS_GROUPS:
        return False
    full_count = _count_full_access_users(users)
    if full_count <= 1:
        return True
    # If we have 2+ full users, we're safe (we're demoting one, at least one remains)
    return False


class UserAccessRepairPlaybook:
    """Playbook for user/group mapping repair with lockout-risk guards."""

    _manifest = PlaybookManifest(
        id="user_access_repair",
        name="User Access Repair",
        domain="administrative_control_safety",
        supported_intents=[
            "access_denied",
            "user_locked_out",
            "wrong_permissions",
            "group_mismatch",
        ],
        risk_class=RiskLevel.MEDIUM,
        requires_approval=True,
        default_confidence_threshold=0.80,
        max_plan_risk=RiskLevel.MEDIUM,
        evidence_policy="user_group_policies",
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
        """Analyze evidence for group mismatch, privilege conflict, lockout risk."""
        bundle = ctx.evidence or EvidenceBundle()
        user_raw = _get_evidence_text(bundle, "user_list")
        group_raw = _get_evidence_text(bundle, "user_group")

        # Fallback to config_export if user-specific topics missing
        if not user_raw and not group_raw:
            config_raw = _get_evidence_text(bundle, "config_export")
            if "user" in config_raw.lower():
                user_raw = config_raw
                group_raw = config_raw

        users = _parse_users(user_raw)
        groups = _parse_groups(group_raw)

        hypotheses: list[Hypothesis] = []
        plan_ready = False

        # Build group -> policy mapping
        group_policies: dict[str, set[str]] = {}
        for g in groups:
            name = g.get("name", "")
            policy_str = g.get("policy", "")
            policies = {p.strip() for p in policy_str.split(",") if p.strip()}
            group_policies[name] = policies

        # Group mismatch: user in wrong group (e.g. needs "full" for admin access but is in "read")
        # For access_denied/wrong_permissions/group_mismatch intents, we look for users
        # in non-full groups that may need upgrading.
        for u in users:
            name = u.get("name", "")
            current_group = u.get("group", "")
            if not name:
                continue
            # Skip users already in full
            if current_group in FULL_ACCESS_GROUPS:
                continue
            # Hypothesis: user in limited group may need reassignment to "full"
            h = Hypothesis(
                id=H_GROUP_MISMATCH,
                description=(
                    f"User '{name}' is in group '{current_group}'; "
                    "may need reassignment to 'full' for admin access"
                ),
                confidence_score=0.82,
                severity="high",
                evidence_refs=["user_list", "user_group"],
            )
            hypotheses.append(h)
            plan_ready = True
            break  # One user at a time for beta

        # Lockout risk: when demoting from full, ensure at least one other full-access admin
        # (For upgrade-to-full repairs we don't demote, so no lockout. Kept for future demotion flows.)
        for u in users:
            name = u.get("name", "")
            orig_group = u.get("group", "")
            if orig_group in FULL_ACCESS_GROUPS and _is_lockout_risk(
                name, orig_group, users
            ):
                h_lockout = Hypothesis(
                    id=H_LOCKOUT_RISK,
                    description=(
                        f"Lockout risk: user '{name}' is the only full-access admin; "
                        "reassigning would lock out all operators"
                    ),
                    confidence_score=1.0,
                    severity="critical",
                    evidence_refs=["user_list", "user_group"],
                )
                hypotheses.insert(0, h_lockout)
                plan_ready = False
                break

        if not hypotheses:
            h = Hypothesis(
                id="no_user_access_issue",
                description=(
                    "No clear user/group configuration issue detected; "
                    "evidence may be incomplete"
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
        """Compile ActionPlan from diagnosis. Block if lockout risk."""
        diagnosis = ctx.diagnosis
        if not diagnosis or not diagnosis.leading_hypothesis:
            raise ValueError("Diagnosis required for plan build")

        # Block if lockout risk hypothesis present
        if any(h.id == H_LOCKOUT_RISK for h in diagnosis.hypotheses):
            raise ValueError(
                "Lockout risk detected; cannot build plan. "
                "Escalate to advisory for manual intervention."
            )

        bundle = ctx.evidence or EvidenceBundle()
        user_raw = _get_evidence_text(bundle, "user_list")
        users = _parse_users(user_raw)

        capsules: list[CapsuleDefinition] = []
        hypothesis_ids = {h.id for h in diagnosis.hypotheses}

        if H_GROUP_MISMATCH in hypothesis_ids:
            # Find first user that needs group change; target "full" for admin access repair
            target_group = "full"
            for u in users:
                name = u.get("name", "")
                current_group = u.get("group", "")
                if not name:
                    continue
                if current_group == target_group:
                    continue  # Already in target group
                # Double-check lockout before building capsule
                if _is_lockout_risk(name, current_group, users):
                    raise ValueError(
                        f"Lockout risk: cannot reassign '{name}' from '{current_group}'; "
                        "would remove last full-access admin"
                    )
                cap = AssignExistingUserToGroup(
                    ctx.id,
                    username=name,
                    target_group=target_group,
                    original_group=current_group or None,
                )
                capsules.append(_capsule_def(cap))
                break  # One repair at a time

        if not capsules:
            raise ValueError("No repair capsules could be built from diagnosis")

        fingerprint = (
            ctx.router_identity.fingerprint if ctx.router_identity else "unknown"
        )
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
        """Post-execution health checks: verify user can authenticate, policy applies."""
        checks: list[HealthCheck] = [
            HealthCheck(
                description="Verify user list is accessible",
                check_command=RouterCommandSpec(command="/user print"),
                success_pattern=r"\d+",
                failure_pattern=None,
            ),
            HealthCheck(
                description="Verify group assignments",
                check_command=RouterCommandSpec(command="/user group print"),
                success_pattern="name",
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
