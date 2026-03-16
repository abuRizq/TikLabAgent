"""PlanCompiler — diagnosis → ActionPlan from matched playbook."""

from datetime import datetime, timedelta

from tiklab_agent.domain.enums import ConnectivityImpact
from tiklab_agent.domain.models import (
    ActionPlan,
    CapsuleDefinition,
    DiagnosisResult,
)
from tiklab_agent.playbooks.protocol import Playbook

from tiklab_agent.planning.constraint import (
    is_executable_connectivity_impact,
    validate_capsules_for_execution,
)


class PlanCompilationError(Exception):
    """Raised when plan compilation fails."""


async def compile_plan(
    ctx,
    diagnosis: DiagnosisResult,
    playbook: Playbook,
    *,
    approval_expiry_seconds: int = 600,
) -> ActionPlan:
    """
    Compile ActionPlan from diagnosis and matched playbook.
    Rejects MANAGEMENT_PATH_CHANGE and UNSAFE_UNKNOWN capsules.
    """
    plan = await playbook.build_plan(ctx)

    # Filter out non-executable capsules
    executable_capsules: list[CapsuleDefinition] = []
    for cap in plan.capsules:
        if cap.connectivity_impact in (
            ConnectivityImpact.MANAGEMENT_PATH_CHANGE,
            ConnectivityImpact.UNSAFE_UNKNOWN,
        ):
            continue  # Skip — advisory only in beta
        executable_capsules.append(cap)

    if not executable_capsules:
        raise PlanCompilationError(
            "No executable capsules (MANAGEMENT_PATH_CHANGE and UNSAFE_UNKNOWN are advisory-only)"
        )

    valid, reason = validate_capsules_for_execution(executable_capsules)
    if not valid:
        raise PlanCompilationError(reason or "Capsule validation failed")

    playbook.validate_plan(plan)

    # Rebuild plan with filtered capsules and correct metadata
    fingerprint = ctx.router_identity.fingerprint if ctx.router_identity else "unknown"
    expires_at = datetime.now() + timedelta(seconds=approval_expiry_seconds)

    return ActionPlan(
        id=plan.id,
        session_id=plan.session_id,
        playbook_id=plan.playbook_id,
        capsules=executable_capsules,
        diagnosis_summary=plan.diagnosis_summary,
        risk_level=plan.risk_level,
        target_router_fingerprint=fingerprint,
        requires_approval=plan.requires_approval,
        created_at=datetime.now(),
        expires_at=expires_at,
    )
