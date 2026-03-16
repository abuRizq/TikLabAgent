"""Flow states: ExploreState, ConvergeState, AdvisoryState, PendingApprovalState, ActState, ReconnectPendingState, RecoverState (US1+US2+US6)."""

import uuid

from tiklab_agent.approval.controller import create_approval_ticket
from tiklab_agent.domain.enums import DiagnosisOutcome, FlowPhase, ReconnectOutcome
from tiklab_agent.domain.models import (
    DiagnosisResult,
    Hypothesis,
    SessionContext,
)
from tiklab_agent.evidence.collector import collect_evidence
from tiklab_agent.log import get_logger
from tiklab_agent.planning.compiler import compile_plan
from tiklab_agent.planning.constraint import evaluate_execution_eligibility
from tiklab_agent.playbooks.registry import PlaybookRegistry
from tiklab_agent.reasoning.advisory_agent import generate_advisory
from tiklab_agent.reasoning.hypothesis_agent import rank_hypotheses
from tiklab_agent.reasoning.intent_agent import normalize_intent
from tiklab_agent.rollback.orchestrator import execute_rollback
from tiklab_agent.rollback.reconnect import wait_for_reconnect
from tiklab_agent.routeros.gateway import RouterGateway

logger = get_logger("flow.states")


async def run_explore(
    ctx: SessionContext,
    gateway: RouterGateway,
    *,
    llm_model: str = "openai:gpt-4o",
) -> None:
    """
    ExploreState: collect multi-source evidence.
    Mutates ctx.evidence in place.
    """
    bundle = await collect_evidence(gateway)
    ctx.evidence = bundle


async def run_converge(
    ctx: SessionContext,
    registry: PlaybookRegistry,
    *,
    llm_model: str = "openai:gpt-4o",
    confidence_threshold: float = 0.80,
    approval_expiry_seconds: int = 600,
) -> tuple[DiagnosisOutcome, FlowPhase, str | None]:
    """
    ConvergeState: normalize intent, match playbooks, diagnose, rank hypotheses.
    Returns (outcome, next_phase, matched_playbook_id).
    """
    # Intent normalization (if not done)
    if ctx.intent is None:
        intent_result = await normalize_intent(
            ctx.problem_description,
            model=llm_model,
        )
        ctx.intent = intent_result
        if intent_result.needs_clarification and not intent_result.selected:
            ctx.diagnosis = DiagnosisResult(
                hypotheses=[],
                leading_hypothesis=None,
                outcome=DiagnosisOutcome.ADVISORY_ONLY,
                confidence=0.0,
                advisory_notes=["Intent unclear; clarification needed."],
            )
            return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None

    intent = ctx.intent.selected or (ctx.intent.candidates[0] if ctx.intent.candidates else None)
    if intent is None:
        ctx.diagnosis = DiagnosisResult(
            hypotheses=[],
            leading_hypothesis=None,
            outcome=DiagnosisOutcome.ADVISORY_ONLY,
            confidence=0.0,
            advisory_notes=["Could not determine intent."],
        )
        return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None

    # Match playbooks
    matches = registry.match(intent)
    if not matches:
        hypotheses = [
            Hypothesis(
                id=str(uuid.uuid4()),
                description="No supported playbook matches this intent.",
                confidence_score=0.5,
                severity="medium",
                evidence_refs=[],
            )
        ]
        ranked, leading_id = await rank_hypotheses(hypotheses, ctx.evidence, model=llm_model)
        leading = next((h for h in ranked if h.id == leading_id), ranked[0] if ranked else None)
        ctx.diagnosis = DiagnosisResult(
            hypotheses=ranked,
            leading_hypothesis=leading,
            outcome=DiagnosisOutcome.ADVISORY_ONLY,
            confidence=leading.confidence_score if leading else 0.0,
            matched_playbook_id=None,
        )
        return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None

    # Multiple playbooks: evidence-based disambiguation
    best_playbook = matches[0]
    best_result: DiagnosisResult | None = None
    best_confidence = 0.0

    for playbook in matches:
        try:
            result = await playbook.diagnose(ctx)
            if result.confidence > best_confidence:
                best_confidence = result.confidence
                best_result = result
                best_playbook = playbook
        except Exception:
            continue

    if best_result is None:
        ctx.diagnosis = DiagnosisResult(
            hypotheses=[],
            leading_hypothesis=None,
            outcome=DiagnosisOutcome.ADVISORY_ONLY,
            confidence=0.0,
            advisory_notes=["Playbook diagnosis failed."],
        )
        return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None

    # Rank hypotheses
    if best_result.hypotheses:
        logger.info(
            "hypothesis_ranking_start",
            extra={
                "playbook_id": best_playbook.manifest.id,
                "hypotheses_count": len(best_result.hypotheses),
            },
        )
        ranked, leading_id = await rank_hypotheses(
            best_result.hypotheses,
            ctx.evidence,
            model=llm_model,
        )
        leading = next((h for h in ranked if h.id == leading_id), ranked[0] if ranked else None)
        best_result = DiagnosisResult(
            hypotheses=ranked,
            leading_hypothesis=leading,
            outcome=best_result.outcome,
            confidence=leading.confidence_score if leading else best_result.confidence,
            evidence_contradictions=best_result.evidence_contradictions,
            matched_playbook_id=best_playbook.manifest.id,
            advisory_notes=best_result.advisory_notes,
        )

    ctx.diagnosis = best_result

    if (
        best_result.outcome == DiagnosisOutcome.PLAN_READY
        and best_result.confidence >= confidence_threshold
    ):
        eligible, reason = evaluate_execution_eligibility(
            best_result, best_playbook, confidence_threshold=confidence_threshold
        )
        if not eligible:
            return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None
        try:
            plan = await compile_plan(
                ctx,
                best_result,
                best_playbook,
                approval_expiry_seconds=approval_expiry_seconds,
            )
        except Exception as e:
            ctx.diagnosis = DiagnosisResult(
                hypotheses=best_result.hypotheses,
                leading_hypothesis=best_result.leading_hypothesis,
                outcome=DiagnosisOutcome.ADVISORY_ONLY,
                confidence=best_result.confidence,
                evidence_contradictions=best_result.evidence_contradictions,
                matched_playbook_id=best_playbook.manifest.id,
                advisory_notes=[f"Plan compilation failed: {e}"],
            )
            return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None
        ctx.plan = plan
        ctx.approval = create_approval_ticket(plan)
        return DiagnosisOutcome.PLAN_READY, FlowPhase.PENDING_APPROVAL, best_playbook.manifest.id
    return DiagnosisOutcome.ADVISORY_ONLY, FlowPhase.ADVISORY, None


async def run_reconnect_pending(
    ctx: SessionContext,
    gateway: RouterGateway,
    max_disconnect_seconds: int,
) -> tuple[FlowPhase, bool]:
    """
    ReconnectPendingState: wait for SSH reconnect, verify identity.
    Returns (next_phase, identity_verified).
    - RECONNECTED_VERIFIED -> ACT, True
    - RECONNECTED_IDENTITY_MISMATCH, RECONNECTED_CHECK_FAILED, TIMEOUT -> ADVISORY, False
    """
    if ctx.plan is None or ctx.router_identity is None:
        return FlowPhase.ADVISORY, False
    result = await wait_for_reconnect(
        gateway,
        timeout_s=max_disconnect_seconds,
        expected_fingerprint=ctx.plan.target_router_fingerprint,
    )
    ctx.reconnect = result
    if result.outcome == ReconnectOutcome.RECONNECTED_VERIFIED:
        return FlowPhase.ACT, True
    return FlowPhase.ADVISORY, False


async def run_recover(
    ctx: SessionContext,
    gateway: RouterGateway,
    *,
    ledger,
) -> FlowPhase:
    """
    RecoverState: execute inverse capsules in reverse order.
    Returns next_phase: ADVISORY (recovered or partial/failed).
    """
    if ctx.plan is None or ctx.execution is None:
        return FlowPhase.ADVISORY
    result = await execute_rollback(
        gateway,
        ctx.plan,
        ctx.execution,
        ctx,
        ledger=ledger,
    )
    ctx.recovery = result
    return FlowPhase.ADVISORY


async def run_advisory(
    ctx: SessionContext,
    *,
    llm_model: str = "openai:gpt-4o",
) -> None:
    """
    AdvisoryState: generate AdvisoryResult from diagnosis context.
    Stores result in a way the engine can expose it (we use diagnosis for now).
    """
    diagnosis = ctx.diagnosis
    if diagnosis is None:
        return

    advisory = await generate_advisory(
        session_id=ctx.id,
        hypotheses=diagnosis.hypotheses,
        confidence=diagnosis.confidence,
        reason=diagnosis.advisory_notes[0] if diagnosis.advisory_notes else "No playbook match",
        evidence_summary=[f"{d.source.value}: {d.topic}" for d in ctx.evidence.items[:10]],
        model=llm_model,
    )
    ctx.advisory_result = advisory
