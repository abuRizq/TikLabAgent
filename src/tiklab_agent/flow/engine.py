"""DynamicFlowEngine — state machine coordinator for US1+US2 (explore, converge, approval, execute)."""

import uuid
from datetime import datetime

from tiklab_agent.approval.controller import (
    approve as approve_ticket,
)
from tiklab_agent.approval.controller import (
    invalidate_on_drift,
    validate_approval_for_execution,
)
from tiklab_agent.approval.controller import (
    reject as reject_ticket,
)
from tiklab_agent.audit.ledger import AuditLedger
from tiklab_agent.config import AgentSettings
from tiklab_agent.domain.enums import ApprovalState, ExecutionOutcome, FlowPhase
from tiklab_agent.domain.models import (
    ConvergeResult,
    ProblemInput,
    ReconnectResult,
    RecoveryResult,
    SessionContext,
)
from tiklab_agent.execution.executor import execute_plan
from tiklab_agent.execution.preflight import run_preflight
from tiklab_agent.flow.states import (
    run_advisory,
    run_converge,
    run_explore,
    run_reconnect_pending,
    run_recover,
)
from tiklab_agent.flow.transitions import validate_transition
from tiklab_agent.log import get_logger
from tiklab_agent.playbooks.registry import PlaybookRegistry
from tiklab_agent.routeros.gateway import RouterConnectionError
from tiklab_agent.routeros.scrapli_gateway import ScrapliRouterGateway
from tiklab_agent.store.sessions import save_session

logger = get_logger("flow.engine")


class DynamicFlowEngine:
    """Central coordinator for the diagnosis flow. US1 scope: explore, converge, advisory."""

    def __init__(
        self,
        *,
        db_conn,
        settings: AgentSettings,
        registry: PlaybookRegistry | None = None,
        gateway=None,
    ) -> None:
        self._conn = db_conn
        self._settings = settings
        self._registry = registry or PlaybookRegistry()
        self._ledger = AuditLedger(db_conn)
        self._gateway_override = gateway

    @property
    def registry(self) -> PlaybookRegistry:
        return self._registry

    async def start_session(self, input: ProblemInput) -> SessionContext:
        """Create session, connect to router, capture identity. Handle unreachable gracefully."""
        session_id = str(uuid.uuid4())
        now = datetime.now()

        if self._gateway_override is not None:
            gateway = self._gateway_override
        else:
            conn_config = self._settings.router.model_copy()
            if input.router_host:
                conn_config.host = input.router_host
            if input.router_port is not None:
                conn_config.port = input.router_port
            gateway = ScrapliRouterGateway(conn_config)

        try:
            await gateway.connect()
            identity = await gateway.fetch_identity()
            await gateway.disconnect()
        except RouterConnectionError as e:
            from tiklab_agent.domain.models import AdvisoryResult

            logger.warning(
                "router_unreachable_at_start",
                extra={"session_id": session_id, "error": str(e)},
            )
            ctx = SessionContext(
                id=session_id,
                phase=FlowPhase.ADVISORY,
                problem_description=input.description,
                router_host=input.router_host,
                router_port=input.router_port,
                router_identity=None,
                created_at=now,
                updated_at=now,
                advisory_result=AdvisoryResult(
                    session_id=session_id,
                    probable_causes=[],
                    confidence=0.0,
                    anomaly_notes=[f"Router unreachable: {e}"],
                    evidence_summary=[],
                    manual_steps=[
                        "Verify router host and port.",
                        "Check SSH connectivity: ssh user@host",
                        "Ensure RouterOS SSH service is enabled.",
                    ],
                    reason="Router unreachable at session start",
                    created_at=now,
                ),
            )
            await save_session(self._conn, ctx)
            await self._ledger.record(
                session_id,
                FlowPhase.EXPLORE,
                "start_session",
                inputs={"description": input.description},
                outcome="router_unreachable",
                error=str(e),
            )
            return ctx

        ctx = SessionContext(
            id=session_id,
            phase=FlowPhase.EXPLORE,
            problem_description=input.description,
            router_host=input.router_host,
            router_port=input.router_port,
            router_identity=identity,
            created_at=now,
            updated_at=now,
        )
        await save_session(self._conn, ctx)
        await self._ledger.record(
            session_id,
            FlowPhase.EXPLORE,
            "start_session",
            inputs={"description": input.description},
            outcome="connected",
            outputs={"fingerprint": identity.fingerprint},
        )
        logger.info(
            "session_started",
            extra={"session_id": session_id, "phase": "explore"},
        )
        return ctx

    async def explore(self, ctx: SessionContext) -> None:
        """Collect multi-source evidence. Mutates ctx.evidence."""
        gateway = self._gateway_for(ctx)
        try:
            await gateway.connect()
            await run_explore(ctx, gateway, llm_model=self._settings.llm_model)
            ctx.phase = FlowPhase.EXPLORE
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)
            await self._ledger.record(
                ctx.id,
                FlowPhase.EXPLORE,
                "explore",
                outputs={"items_count": len(ctx.evidence.items)},
                outcome="success",
            )
            logger.info(
                "explore_complete",
                extra={"session_id": ctx.id, "items_count": len(ctx.evidence.items)},
            )
        finally:
            await gateway.disconnect()

    async def converge(self, ctx: SessionContext) -> ConvergeResult:
        """Generate hypotheses, rank, determine PLAN_READY vs ADVISORY_ONLY."""
        validate_transition(ctx.phase, FlowPhase.CONVERGE)
        ctx.phase = FlowPhase.CONVERGE
        ctx.updated_at = datetime.now()

        outcome, next_phase, matched_id = await run_converge(
            ctx,
            self._registry,
            llm_model=self._settings.llm_model,
            confidence_threshold=self._settings.default_confidence_threshold,
            approval_expiry_seconds=self._settings.approval_expiry_seconds,
        )

        contradictions = bool(ctx.diagnosis and ctx.diagnosis.evidence_contradictions)
        if contradictions and ctx.explore_iterations < ctx.max_explore_iterations:
            ctx.explore_iterations += 1
            ctx.phase = FlowPhase.EXPLORE
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)
            await self._ledger.record(
                ctx.id,
                FlowPhase.CONVERGE,
                "converge",
                outcome="contradictions_back_to_explore",
                outputs={"explore_iterations": ctx.explore_iterations},
            )
            logger.info(
                "converge_contradictions",
                extra={
                    "session_id": ctx.id,
                    "explore_iterations": ctx.explore_iterations,
                },
            )
            return ConvergeResult(
                outcome=outcome,
                next_phase=FlowPhase.EXPLORE,
                contradictions_found=True,
                matched_playbook_id=matched_id,
                confidence=ctx.diagnosis.confidence if ctx.diagnosis else 0.0,
                reason="Contradictions detected, re-exploring",
            )

        logger.info(
            "converge_complete",
            extra={
                "session_id": ctx.id,
                "outcome": outcome.value,
                "next_phase": next_phase.value,
                "matched_playbook_id": matched_id,
            },
        )
        ctx.phase = next_phase
        ctx.updated_at = datetime.now()
        await save_session(self._conn, ctx)
        await self._ledger.record(
            ctx.id,
            FlowPhase.CONVERGE,
            "converge",
            outcome=outcome.value,
            outputs={
                "next_phase": next_phase.value,
                "matched_playbook_id": matched_id,
                "confidence": ctx.diagnosis.confidence if ctx.diagnosis else 0.0,
            },
        )

        if next_phase == FlowPhase.ADVISORY:
            await run_advisory(ctx, llm_model=self._settings.llm_model)
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)

        return ConvergeResult(
            outcome=outcome,
            next_phase=next_phase,
            contradictions_found=contradictions,
            matched_playbook_id=matched_id,
            confidence=ctx.diagnosis.confidence if ctx.diagnosis else 0.0,
            reason=None,
        )

    def _gateway_for(self, ctx: SessionContext):
        """Build gateway for session (uses override or settings + session overrides)."""
        if self._gateway_override is not None:
            return self._gateway_override
        conn = self._settings.router.model_copy()
        if ctx.router_host:
            conn.host = ctx.router_host
        if ctx.router_port is not None:
            conn.port = ctx.router_port
        return ScrapliRouterGateway(conn)

    async def await_approval(self, ctx: SessionContext) -> ApprovalState:
        """Return current approval state. For HTTP, approval happens via POST."""
        if ctx.approval is None:
            return ApprovalState.PENDING
        return ctx.approval.state

    async def approve(self, ctx: SessionContext, *, approver: str = "operator") -> None:
        """Approve the plan. Updates ctx.approval in place."""
        if ctx.approval is None or ctx.plan is None:
            return
        approve_ticket(ctx.approval, approver=approver)
        ctx.phase = FlowPhase.ACT
        ctx.updated_at = datetime.now()
        await save_session(self._conn, ctx)
        logger.info(
            "approval_granted",
            extra={"session_id": ctx.id, "approver": approver},
        )
        await self._ledger.record(
            ctx.id,
            FlowPhase.PENDING_APPROVAL,
            "approve",
            inputs={"approver": approver},
            outcome="approved",
        )

    async def reject(self, ctx: SessionContext, *, reason: str = "") -> None:
        """Reject the plan. Updates ctx.approval, transitions to terminal."""
        if ctx.approval is None:
            return
        reject_ticket(ctx.approval, reason=reason)
        ctx.phase = FlowPhase.ADVISORY
        ctx.updated_at = datetime.now()
        await save_session(self._conn, ctx)
        await self._ledger.record(
            ctx.id,
            FlowPhase.PENDING_APPROVAL,
            "reject",
            inputs={"reason": reason},
            outcome="rejected",
        )

    async def execute(self, ctx: SessionContext):
        """Run preflight drift check, then execute capsules stepwise."""
        validate_transition(ctx.phase, FlowPhase.ACT)
        if ctx.plan is None or ctx.approval is None:
            return None
        gateway = self._gateway_for(ctx)
        try:
            await gateway.connect()
            identity = await gateway.fetch_identity()
            preflight = await run_preflight(gateway, ctx.plan, identity)
            if not preflight.passed:
                invalidate_on_drift(ctx.approval)
                ctx.phase = FlowPhase.CONVERGE
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
                await self._ledger.record(
                    ctx.id,
                    FlowPhase.ACT,
                    "preflight_failed",
                    outcome="drift_invalidated",
                    error=preflight.details,
                )
                return None
            valid, reason = validate_approval_for_execution(ctx.approval, ctx.plan, preflight)
            if not valid:
                logger.warning(
                    "approval_invalidated",
                    extra={"session_id": ctx.id, "reason": reason},
                )
                invalidate_on_drift(ctx.approval)
                ctx.phase = FlowPhase.CONVERGE
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
                return None
            result = await execute_plan(
                gateway,
                ctx.plan,
                ctx,
                ledger=self._ledger,
                artifacts_root=self._settings.artifacts_dir,
            )
            ctx.execution = result
            if result.outcome == ExecutionOutcome.DISCONNECT:
                ctx.phase = FlowPhase.RECONNECT_PENDING
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
                await self._ledger.record(
                    ctx.id,
                    FlowPhase.ACT,
                    "execute_disconnect",
                    outputs={"outcome": "disconnect"},
                    outcome="disconnect",
                )
                return result
            if result.outcome == ExecutionOutcome.POST_CHECK_FAILED:
                ctx.phase = FlowPhase.RECOVER
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
                await self._ledger.record(
                    ctx.id,
                    FlowPhase.ACT,
                    "execute_post_check_failed",
                    outputs={"outcome": "post_check_failed"},
                    outcome="post_check_failed",
                )
                return result
            ctx.phase = FlowPhase.ADVISORY  # terminal for success
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)
            logger.info(
                "execute_complete",
                extra={"session_id": ctx.id, "outcome": result.outcome.value},
            )
            await self._ledger.record(
                ctx.id,
                FlowPhase.ACT,
                "execute_complete",
                outputs={"outcome": result.outcome.value},
                outcome=result.outcome.value,
            )
            return result
        finally:
            await gateway.disconnect()

    async def reconnect(self, ctx: SessionContext) -> ReconnectResult | None:
        """Wait for SSH reconnect within max_disconnect_seconds, verify identity."""
        validate_transition(ctx.phase, FlowPhase.RECONNECT_PENDING)
        if ctx.plan is None or ctx.execution is None:
            return None
        capsule_by_id = {c.id: c for c in ctx.plan.capsules}
        last_record = ctx.execution.capsule_records[-1] if ctx.execution.capsule_records else None
        cap = capsule_by_id.get(last_record.capsule_id) if last_record else None
        timeout_s = cap.max_disconnect_seconds if cap else 30
        gateway = self._gateway_for(ctx)
        try:
            next_phase, verified = await run_reconnect_pending(
                ctx, gateway, max_disconnect_seconds=timeout_s
            )
            ctx.phase = next_phase
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)
            await self._ledger.record(
                ctx.id,
                FlowPhase.RECONNECT_PENDING,
                "reconnect_complete",
                outputs={"outcome": ctx.reconnect.outcome.value if ctx.reconnect else "unknown"},
                outcome=ctx.reconnect.outcome.value if ctx.reconnect else "unknown",
            )
            if verified and next_phase == FlowPhase.ACT:
                result = await execute_plan(
                    gateway,
                    ctx.plan,
                    ctx,
                    ledger=self._ledger,
                    artifacts_root=self._settings.artifacts_dir,
                    resume_after=last_record.capsule_id if last_record else None,
                )
                ctx.execution = result
                if result.outcome == ExecutionOutcome.DISCONNECT:
                    ctx.phase = FlowPhase.RECONNECT_PENDING
                elif result.outcome == ExecutionOutcome.POST_CHECK_FAILED:
                    ctx.phase = FlowPhase.RECOVER
                else:
                    ctx.phase = FlowPhase.ADVISORY
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
            return ctx.reconnect
        finally:
            await gateway.disconnect()

    async def recover(self, ctx: SessionContext) -> RecoveryResult | None:
        """Apply inverse capsules in reverse order. Escalate to advisory if recovery fails."""
        validate_transition(ctx.phase, FlowPhase.RECOVER)
        if ctx.plan is None or ctx.execution is None:
            return None
        gateway = self._gateway_for(ctx)
        try:
            await gateway.connect()
            next_phase = await run_recover(ctx, gateway, ledger=self._ledger)
            ctx.phase = next_phase
            ctx.updated_at = datetime.now()
            await save_session(self._conn, ctx)
            await self._ledger.record(
                ctx.id,
                FlowPhase.RECOVER,
                "recover_complete",
                outputs={"outcome": ctx.recovery.outcome.value if ctx.recovery else "unknown"},
                outcome=ctx.recovery.outcome.value if ctx.recovery else "unknown",
            )
            if next_phase == FlowPhase.ADVISORY and ctx.recovery:
                await run_advisory(ctx, llm_model=self._settings.llm_model)
                ctx.updated_at = datetime.now()
                await save_session(self._conn, ctx)
            return ctx.recovery
        finally:
            await gateway.disconnect()
