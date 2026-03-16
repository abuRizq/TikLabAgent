"""ConstraintField — evaluate execution eligibility."""

from tiklab_agent.domain.enums import ConnectivityImpact
from tiklab_agent.domain.models import (
    CapsuleDefinition,
    DiagnosisOutcome,
    DiagnosisResult,
)
from tiklab_agent.playbooks.protocol import Playbook


def is_executable_connectivity_impact(impact: ConnectivityImpact) -> bool:
    """Only NONE and EXPECTED_TRANSIENT_DISCONNECT are executable in beta."""
    return impact in (
        ConnectivityImpact.NONE,
        ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT,
    )


def evaluate_execution_eligibility(
    diagnosis: DiagnosisResult,
    playbook: Playbook,
    *,
    confidence_threshold: float = 0.80,
) -> tuple[bool, str | None]:
    """
    Evaluate whether execution is eligible.
    Returns (eligible, reason_if_not).
    """
    if diagnosis.outcome != DiagnosisOutcome.PLAN_READY:
        return False, "Diagnosis outcome is not PLAN_READY"

    if diagnosis.confidence < confidence_threshold:
        return (
            False,
            f"Confidence {diagnosis.confidence:.2f} below threshold {confidence_threshold}",
        )

    if diagnosis.evidence_contradictions:
        return False, "Evidence contradictions detected"

    if diagnosis.matched_playbook_id != playbook.manifest.id:
        return False, "Matched playbook does not match"

    return True, None


def validate_capsules_for_execution(capsules: list[CapsuleDefinition]) -> tuple[bool, str | None]:
    """
    Validate that all capsules have inverses, post-checks, and executable connectivity impact.
    Returns (valid, reason_if_not).
    """
    for cap in capsules:
        if not cap.inverse_steps:
            return False, f"Capsule {cap.id} has no inverse steps"
        if not cap.post_checks:
            return False, f"Capsule {cap.id} has no post-checks"
        if not is_executable_connectivity_impact(cap.connectivity_impact):
            return False, (
                f"Capsule {cap.id} has non-executable connectivity impact "
                f"{cap.connectivity_impact.value} (beta allows only none, expected_transient_disconnect)"
            )
    return True, None
