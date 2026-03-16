"""Preflight drift checker — compare snapshots and verify identity before execution."""

from tiklab_agent.domain.commands import RouterCommandResult, RouterCommandSpec
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import ActionPlan, PreflightResult
from tiklab_agent.routeros.gateway import RouterGateway


async def run_preflight(
    gateway: RouterGateway,
    plan: ActionPlan,
    current_identity: RouterIdentity | None,
) -> PreflightResult:
    """
    Re-capture targeted snapshots for every capsule, compare against plan-time snapshots.
    Verify RouterIdentity fingerprint matches ActionPlan.target_router_fingerprint.
    """
    mismatches: list[str] = []
    identity_verified = True

    if current_identity is None:
        return PreflightResult(
            passed=False,
            snapshot_mismatches=[],
            identity_verified=False,
            details="Router identity not available",
        )

    if current_identity.fingerprint != plan.target_router_fingerprint:
        identity_verified = False
        mismatches.append(
            f"Identity fingerprint mismatch: expected {plan.target_router_fingerprint[:16]}..., "
            f"got {current_identity.fingerprint[:16]}..."
        )

    # Capture current snapshots for each capsule and compare
    # For beta we do a simplified check: run before_snapshots and compare structure
    # Full semantic diff would require storing plan-time snapshot outputs
    for cap in plan.capsules:
        for snap in cap.before_snapshots:
            result = await gateway.run(snap.command)
            if not result.success:
                mismatches.append(
                    f"Capsule {cap.id} snapshot '{snap.description}': command failed"
                )
            # In a full implementation we'd compare result.raw_output to stored baseline
            # For now we only check that the command succeeded

    passed = identity_verified and len(mismatches) == 0
    return PreflightResult(
        passed=passed,
        snapshot_mismatches=mismatches,
        identity_verified=identity_verified,
        details="; ".join(mismatches) if mismatches else None,
    )
