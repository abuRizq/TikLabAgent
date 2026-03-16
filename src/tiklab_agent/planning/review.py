"""PlanReviewBuilder — operator-facing review artifact."""

from datetime import datetime

from tiklab_agent.domain.models import ActionPlan, ApprovalTicket


class PlanReviewArtifact:
    """Operator-facing review artifact for plan approval."""

    def __init__(
        self,
        plan: ActionPlan,
        approval: ApprovalTicket | None = None,
    ) -> None:
        self.plan = plan
        self.approval = approval

    @property
    def session_id(self) -> str:
        return self.plan.session_id

    @property
    def plan_id(self) -> str:
        return self.plan.id

    @property
    def diagnosis_summary(self) -> str:
        return self.plan.diagnosis_summary

    @property
    def risk_level(self) -> str:
        return self.plan.risk_level.value

    @property
    def plan_hash(self) -> str:
        return self.plan.plan_hash

    @property
    def target_router_fingerprint(self) -> str:
        return self.plan.target_router_fingerprint

    @property
    def expires_at(self) -> datetime | None:
        return self.plan.expires_at

    @property
    def seconds_until_expiry(self) -> float | None:
        """Seconds until approval expires. None if no expiry."""
        if self.plan.expires_at is None:
            return None
        delta = self.plan.expires_at - datetime.now()
        return max(0.0, delta.total_seconds())

    @property
    def capsule_summaries(self) -> list[dict]:
        """List of capsule summary dicts for display."""
        result = []
        for i, cap in enumerate(self.plan.capsules, 1):
            result.append(
                {
                    "index": i,
                    "id": cap.id,
                    "summary": cap.summary,
                    "commands": [c.command for c in cap.commands],
                    "inverse_steps": [c.command for c in cap.inverse_steps],
                    "connectivity_impact": cap.connectivity_impact.value,
                    "risk_level": cap.risk_level.value,
                }
            )
        return result

    def to_dict(self) -> dict:
        """Serialize for JSON/API."""
        return {
            "session_id": self.session_id,
            "plan_id": self.plan_id,
            "diagnosis_summary": self.diagnosis_summary,
            "risk_level": self.risk_level,
            "plan_hash": self.plan_hash,
            "target_router_fingerprint": self.target_router_fingerprint,
            "expires_at": self.plan.expires_at.isoformat() if self.plan.expires_at else None,
            "seconds_until_expiry": self.seconds_until_expiry,
            "capsules": self.capsule_summaries,
        }


def build_review_artifact(
    plan: ActionPlan,
    approval: ApprovalTicket | None = None,
) -> PlanReviewArtifact:
    """Build operator-facing review artifact from plan and optional approval."""
    return PlanReviewArtifact(plan=plan, approval=approval)
