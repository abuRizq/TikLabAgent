"""DynamicFlowEngine — state machine coordinator for US1 (explore, converge, advisory)."""

import uuid
from datetime import datetime

from tiklab_agent.audit.ledger import AuditLedger
from tiklab_agent.config import AgentSettings, RouterConnection
from tiklab_agent.domain.enums import FlowPhase
from tiklab_agent.domain.models import ConvergeResult, DiagnosisOutcome, ProblemInput, SessionContext
from tiklab_agent.flow.states import run_advisory, run_converge, run_explore
from tiklab_agent.flow.transitions import validate_transition
from tiklab_agent.playbooks.registry import PlaybookRegistry
from tiklab_agent.routeros.gateway import RouterConnectionError
from tiklab_agent.routeros.scrapli_gateway import ScrapliRouterGateway
from tiklab_agent.store.sessions import load_session, save_session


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
            return ConvergeResult(
                outcome=outcome,
                next_phase=FlowPhase.EXPLORE,
                contradictions_found=True,
                matched_playbook_id=matched_id,
                confidence=ctx.diagnosis.confidence if ctx.diagnosis else 0.0,
                reason="Contradictions detected, re-exploring",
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
