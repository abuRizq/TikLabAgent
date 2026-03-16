"""Flow transition guards and validators."""

from tiklab_agent.domain.enums import ApprovalState, FlowPhase


class InvalidTransitionError(Exception):
    """Raised when an illegal phase transition is attempted."""


def can_explore_to_converge(ctx) -> bool:
    """EXPLORE → CONVERGE: sufficient evidence collected."""
    return (
        ctx.phase == FlowPhase.EXPLORE
        and ctx.evidence is not None
        and len(ctx.evidence.items) > 0
    )


def can_converge_to_explore(ctx) -> bool:
    """CONVERGE → EXPLORE: contradictions detected, under max iterations."""
    return (
        ctx.phase == FlowPhase.CONVERGE
        and ctx.explore_iterations < ctx.max_explore_iterations
    )


def can_converge_to_advisory(ctx) -> bool:
    """CONVERGE → ADVISORY: no playbook match or low confidence."""
    return ctx.phase == FlowPhase.CONVERGE


def can_converge_to_pending_approval(ctx) -> bool:
    """CONVERGE → PENDING_APPROVAL: plan ready (US2)."""
    return ctx.phase == FlowPhase.CONVERGE and ctx.plan is not None


def can_pending_approval_to_act(ctx) -> bool:
    """PENDING_APPROVAL → ACT: approved and preflight clean."""
    return (
        ctx.phase == FlowPhase.PENDING_APPROVAL
        and ctx.approval is not None
        and ctx.approval.state == ApprovalState.APPROVED
    )


def validate_transition(from_phase: FlowPhase, to_phase: FlowPhase) -> None:
    """Validate that the transition is legal. Raises InvalidTransitionError if not."""
    allowed: dict[FlowPhase, list[FlowPhase]] = {
        FlowPhase.EXPLORE: [FlowPhase.CONVERGE],
        FlowPhase.CONVERGE: [
            FlowPhase.EXPLORE,
            FlowPhase.ADVISORY,
            FlowPhase.PENDING_APPROVAL,
        ],
        FlowPhase.PENDING_APPROVAL: [FlowPhase.CONVERGE, FlowPhase.ACT, FlowPhase.ADVISORY],
        FlowPhase.ACT: [FlowPhase.RECONNECT_PENDING, FlowPhase.RECOVER, FlowPhase.ADVISORY],
        FlowPhase.RECONNECT_PENDING: [FlowPhase.ACT, FlowPhase.RECOVER, FlowPhase.ADVISORY],
        FlowPhase.RECOVER: [FlowPhase.ADVISORY],
        FlowPhase.ADVISORY: [],  # terminal
    }
    if to_phase not in allowed.get(from_phase, []):
        raise InvalidTransitionError(
            f"Invalid transition: {from_phase.value} → {to_phase.value}"
        )
