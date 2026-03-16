"""RollbackOrchestrator — execute inverse capsules in reverse order."""

from tiklab_agent.audit.ledger import AuditLedger
from tiklab_agent.domain.enums import ExecutionOutcome, FlowPhase, RecoveryOutcome
from tiklab_agent.domain.models import (
    ActionPlan,
    CapsuleDefinition,
    ExecutionResult,
    RecoveryResult,
    RollbackPlan,
)
from tiklab_agent.health.checks import run_health_checks
from tiklab_agent.log import get_logger
from tiklab_agent.routeros.gateway import RouterGateway

logger = get_logger("rollback.orchestrator")


def _build_rollback_plan(plan: ActionPlan, execution: ExecutionResult) -> RollbackPlan:
    """Compute inverse sequence from executed capsules in reverse order."""
    capsule_by_id = {c.id: c for c in plan.capsules}
    inverse_capsules: list[CapsuleDefinition] = []
    for rec in reversed(execution.capsule_records):
        if rec.outcome is ExecutionOutcome.SUCCESS:
            cap = capsule_by_id.get(rec.capsule_id)
            if cap and cap.inverse_steps:
                inverse_capsules.append(cap)
    return RollbackPlan(
        plan_id=plan.id,
        inverse_capsules=inverse_capsules,
        recovery_capsules=[],
    )


async def execute_rollback(
    gateway: RouterGateway,
    plan: ActionPlan,
    execution: ExecutionResult,
    ctx,
    *,
    ledger: AuditLedger,
) -> RecoveryResult:
    """
    Apply inverse capsules in reverse execution order.
    Run verification (post-checks in reverse) after each inverse.
    Stop and escalate on inverse failure.
    """
    rollback = _build_rollback_plan(plan, execution)
    total = sum(len(c.inverse_steps) for c in rollback.inverse_capsules)
    executed = 0

    logger.info(
        "rollback_started",
        extra={
            "session_id": ctx.id,
            "inverse_capsules_count": len(rollback.inverse_capsules),
        },
    )
    await ledger.record(
        ctx.id,
        FlowPhase.RECOVER,
        "rollback_start",
        inputs={"inverse_capsules_count": len(rollback.inverse_capsules)},
        outcome="started",
    )

    for cap in rollback.inverse_capsules:
        for cmd in cap.inverse_steps:
            try:
                result = await gateway.run(cmd)
                executed += 1
                if not result.success:
                    await ledger.record(
                        ctx.id,
                        FlowPhase.RECOVER,
                        "inverse_step_failed",
                        inputs={"capsule_id": cap.id, "command": cmd.command},
                        outcome="failure",
                        error=result.error_message,
                    )
                    return RecoveryResult(
                        outcome=RecoveryOutcome.RECOVERY_FAILED,
                        inverse_steps_executed=executed,
                        inverse_steps_total=total,
                        failed_step=cap.id,
                        error=result.error_message or "Inverse command failed",
                    )
            except Exception as e:
                await ledger.record(
                    ctx.id,
                    FlowPhase.RECOVER,
                    "inverse_step_exception",
                    inputs={"capsule_id": cap.id},
                    outcome="failure",
                    error=str(e),
                )
                return RecoveryResult(
                    outcome=RecoveryOutcome.RECOVERY_FAILED,
                    inverse_steps_executed=executed,
                    inverse_steps_total=total,
                    failed_step=cap.id,
                    error=str(e),
                )

        # Run verification: preconditions (state-before-apply) after each inverse
        if cap.preconditions:
            for cond in cap.preconditions:
                try:
                    result = await gateway.run(cond.check_command)
                    if not result.success or (
                        cond.expected_pattern
                        and cond.expected_pattern not in (result.raw_output or "")
                    ):
                        await ledger.record(
                            ctx.id,
                            FlowPhase.RECOVER,
                            "rollback_verification_failed",
                            inputs={"capsule_id": cap.id},
                            outcome="partial_recovery",
                            error="Precondition check failed after inverse",
                        )
                        return RecoveryResult(
                            outcome=RecoveryOutcome.PARTIAL_RECOVERY,
                            inverse_steps_executed=executed,
                            inverse_steps_total=total,
                            failed_step=cap.id,
                            error="Verification failed after inverse",
                        )
                except Exception as e:
                    await ledger.record(
                        ctx.id,
                        FlowPhase.RECOVER,
                        "rollback_verification_exception",
                        inputs={"capsule_id": cap.id},
                        outcome="partial_recovery",
                        error=str(e),
                    )
                    return RecoveryResult(
                        outcome=RecoveryOutcome.PARTIAL_RECOVERY,
                        inverse_steps_executed=executed,
                        inverse_steps_total=total,
                        failed_step=cap.id,
                        error=str(e),
                    )
        elif cap.post_checks:
            # Fallback: run post-checks in reverse as verification
            reversed_checks = list(reversed(cap.post_checks))
            check_results = await run_health_checks(gateway, reversed_checks)
            all_passed = all(cr.passed for cr in check_results)
            if not all_passed:
                await ledger.record(
                    ctx.id,
                    FlowPhase.RECOVER,
                    "rollback_verification_failed",
                    inputs={"capsule_id": cap.id},
                    outcome="partial_recovery",
                    error="Post-check failed after inverse",
                )
                return RecoveryResult(
                    outcome=RecoveryOutcome.PARTIAL_RECOVERY,
                    inverse_steps_executed=executed,
                    inverse_steps_total=total,
                    failed_step=cap.id,
                    error="Verification failed after inverse",
                )

        await ledger.record(
            ctx.id,
            FlowPhase.RECOVER,
            "inverse_capsule_completed",
            inputs={"capsule_id": cap.id},
            outcome="success",
        )

    logger.info(
        "rollback_complete",
        extra={"session_id": ctx.id, "inverse_steps_executed": executed},
    )
    await ledger.record(
        ctx.id,
        FlowPhase.RECOVER,
        "rollback_complete",
        outputs={"inverse_steps_executed": executed},
        outcome="recovered",
    )

    return RecoveryResult(
        outcome=RecoveryOutcome.RECOVERED,
        inverse_steps_executed=executed,
        inverse_steps_total=total,
    )
