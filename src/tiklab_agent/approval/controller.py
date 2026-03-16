"""ApprovalController — ticket lifecycle and validation."""

import uuid
from datetime import datetime

from tiklab_agent.domain.enums import ApprovalState
from tiklab_agent.domain.models import ActionPlan, ApprovalTicket, PreflightResult


class ApprovalError(Exception):
    """Raised when approval operation fails."""


def create_approval_ticket(
    plan: ActionPlan,
    *,
    ticket_id: str | None = None,
) -> ApprovalTicket:
    """Create ApprovalTicket bound to plan_hash, router_fingerprint, and expiry."""
    return ApprovalTicket(
        id=ticket_id or str(uuid.uuid4()),
        plan_hash=plan.plan_hash,
        router_fingerprint=plan.target_router_fingerprint,
        state=ApprovalState.PENDING,
        created_at=datetime.now(),
        expires_at=plan.expires_at or datetime.now(),
    )


def approve(
    ticket: ApprovalTicket,
    *,
    approver: str = "operator",
) -> ApprovalTicket:
    """
    Approve the ticket. Verifies not expired.
    Returns updated ticket (caller should persist).
    """
    if ticket.state != ApprovalState.PENDING:
        raise ApprovalError(f"Ticket not pending: {ticket.state.value}")
    if ticket.is_expired:
        raise ApprovalError("Approval expired")
    ticket.state = ApprovalState.APPROVED
    ticket.approved_at = datetime.now()
    ticket.approver = approver
    return ticket


def reject(
    ticket: ApprovalTicket,
    *,
    reason: str = "",
) -> ApprovalTicket:
    """Reject the ticket."""
    if ticket.state != ApprovalState.PENDING:
        raise ApprovalError(f"Ticket not pending: {ticket.state.value}")
    ticket.state = ApprovalState.REJECTED
    ticket.rejection_reason = reason
    return ticket


def invalidate_on_drift(ticket: ApprovalTicket) -> ApprovalTicket:
    """Invalidate ticket when preflight drift is detected."""
    ticket.state = ApprovalState.INVALIDATED
    return ticket


def check_expiry(ticket: ApprovalTicket) -> bool:
    """Return True if ticket is expired (and still pending)."""
    return ticket.is_expired


def validate_approval_for_execution(
    ticket: ApprovalTicket,
    plan: ActionPlan,
    preflight: PreflightResult,
) -> tuple[bool, str | None]:
    """
    Validate that approval is valid for execution.
    Returns (valid, reason_if_not).
    """
    if ticket.state != ApprovalState.APPROVED:
        return False, f"Ticket not approved: {ticket.state.value}"
    if ticket.plan_hash != plan.plan_hash:
        return False, "Plan hash mismatch"
    if ticket.router_fingerprint != plan.target_router_fingerprint:
        return False, "Router fingerprint mismatch"
    if ticket.approved_at is None:
        return False, "Approval timestamp missing"
    if not preflight.passed:
        return False, preflight.details or "Preflight drift check failed"
    if not preflight.identity_verified:
        return False, "Router identity not verified"
    return True, None
