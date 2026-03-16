"""SafeExecutor — stepwise capsule execution with baseline capture and post-checks."""

from datetime import datetime

from tiklab_agent.audit.ledger import AuditLedger
from tiklab_agent.domain.commands import RouterCommandResult
from tiklab_agent.domain.enums import ExecutionOutcome, FlowPhase
from tiklab_agent.domain.models import (
    ActionPlan,
    CapsuleExecutionRecord,
    ExecutionResult,
)
from tiklab_agent.health.checks import run_health_checks
from tiklab_agent.routeros.gateway import RouterGateway
from tiklab_agent.store.artifacts import store_export_baseline, store_backup_ref


async def execute_plan(
    gateway: RouterGateway,
    plan: ActionPlan,
    ctx,
    *,
    ledger: AuditLedger,
    artifacts_root: str,
) -> ExecutionResult:
    """
    Capture export baseline and backup before first mutation.
    Execute capsules stepwise: re-check preconditions → capture before-snapshots →
    run commands → run post-checks → record result.
    Stop on first critical failure.
    Caller must run preflight and validate approval before calling.
    """
    # Capture export baseline and backup before first mutation
    export_output = await gateway.export_compact()
    store_export_baseline(artifacts_root, ctx.id, export_output)
    backup_name = f"tiklab-pre-{ctx.id[:8]}"
    backup_filename = await gateway.create_backup(backup_name)
    store_backup_ref(artifacts_root, ctx.id, backup_filename)

    await ledger.record(
        ctx.id,
        FlowPhase.ACT,
        "baseline_captured",
        outputs={"export": "stored", "backup": backup_filename},
        outcome="success",
    )

    records: list[CapsuleExecutionRecord] = []
    outcome = ExecutionOutcome.SUCCESS

    for cap in plan.capsules:
        started_at = datetime.now()
        record = CapsuleExecutionRecord(
            capsule_id=cap.id,
            started_at=started_at,
        )

        # Re-check preconditions
        for cond in cap.preconditions:
            result = await gateway.run(cond.check_command)
            if not result.success or (
                cond.expected_pattern
                and cond.expected_pattern not in (result.raw_output or "")
            ):
                record.completed_at = datetime.now()
                record.outcome = ExecutionOutcome.CRITICAL_FAILURE
                record.error = f"Precondition failed: {cond.description}"
                records.append(record)
                await ledger.record(
                    ctx.id,
                    FlowPhase.ACT,
                    "capsule_precondition_failed",
                    inputs={"capsule_id": cap.id},
                    outcome="critical_failure",
                    error=record.error,
                )
                return ExecutionResult(
                    plan_id=plan.id,
                    capsule_records=records,
                    outcome=ExecutionOutcome.CRITICAL_FAILURE,
                    completed_at=datetime.now(),
                    error=record.error,
                )

        # Capture before-snapshots
        for snap in cap.before_snapshots:
            r = await gateway.run(snap.command)
            record.before_snapshot_results.append(r)

        # Run commands
        for cmd in cap.commands:
            r = await gateway.run(cmd)
            record.commands_executed.append(r)
            if not r.success:
                record.completed_at = datetime.now()
                record.outcome = ExecutionOutcome.CRITICAL_FAILURE
                record.error = r.error_message or "Command failed"
                records.append(record)
                await ledger.record(
                    ctx.id,
                    FlowPhase.ACT,
                    "capsule_command_failed",
                    inputs={"capsule_id": cap.id, "command": cmd.command},
                    outcome="critical_failure",
                    error=record.error,
                )
                return ExecutionResult(
                    plan_id=plan.id,
                    capsule_records=records,
                    outcome=ExecutionOutcome.CRITICAL_FAILURE,
                    completed_at=datetime.now(),
                    error=record.error,
                )

        # Run post-checks
        check_results = await run_health_checks(gateway, cap.post_checks)
        for i, cr in enumerate(check_results):
            cmd = cap.post_checks[i].check_command
            record.post_check_results.append(
                RouterCommandResult(
                    command=cmd,
                    raw_output=cr.raw_output,
                    success=cr.passed,
                    error_message=cr.error,
                    elapsed_ms=0,
                )
            )

        all_passed = all(cr.passed for cr in check_results)
        record.completed_at = datetime.now()
        if not all_passed:
            record.outcome = ExecutionOutcome.POST_CHECK_FAILED
            record.error = "Post-check failed"
            outcome = ExecutionOutcome.POST_CHECK_FAILED
            records.append(record)
            await ledger.record(
                ctx.id,
                FlowPhase.ACT,
                "capsule_post_check_failed",
                inputs={"capsule_id": cap.id},
                outcome="post_check_failed",
                error=record.error,
            )
            return ExecutionResult(
                plan_id=plan.id,
                capsule_records=records,
                outcome=ExecutionOutcome.POST_CHECK_FAILED,
                completed_at=datetime.now(),
                error=record.error,
            )

        record.outcome = ExecutionOutcome.SUCCESS
        records.append(record)
        await ledger.record(
            ctx.id,
            FlowPhase.ACT,
            "capsule_completed",
            inputs={"capsule_id": cap.id},
            outcome="success",
        )

    return ExecutionResult(
        plan_id=plan.id,
        capsule_records=records,
        outcome=ExecutionOutcome.SUCCESS,
        completed_at=datetime.now(),
    )
