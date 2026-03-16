"""Domain models for session state, evidence, diagnosis, plans, and audit."""

import hashlib
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, computed_field, model_validator

from tiklab_agent.domain.commands import RouterCommandResult, RouterCommandSpec
from tiklab_agent.domain.enums import (
    ApprovalState,
    ConnectivityImpact,
    DiagnosisOutcome,
    EvidenceSource,
    ExecutionOutcome,
    FlowPhase,
    ReconnectOutcome,
    RecoveryOutcome,
    RiskLevel,
)
from tiklab_agent.domain.identity import RouterIdentity

if TYPE_CHECKING:
    pass


# --- Flow Input and Output ---


class ProblemInput(BaseModel):
    """Entry point for a new session."""

    description: str
    router_host: str | None = None
    router_port: int | None = None
    operator: str = "local"


class ConvergeResult(BaseModel):
    """Return value of DynamicFlowEngine.converge()."""

    outcome: DiagnosisOutcome
    next_phase: FlowPhase
    contradictions_found: bool = False
    matched_playbook_id: str | None = None
    confidence: float = 0.0
    reason: str | None = None


# --- Log Entry ---


class LogEntry(BaseModel):
    """Timestamped log message from the router."""

    timestamp: datetime
    topic: str
    message: str
    level: str | None = None


# --- Evidence ---


class EvidenceItem(BaseModel):
    """Single evidence item with source and collection metadata."""

    id: str
    source: EvidenceSource
    topic: str
    raw_output: str
    collected_at: datetime
    collection_method: str
    structured_data: dict | None = None
    error: str | None = None


class EvidenceBundle(BaseModel):
    """Aggregated multi-source evidence."""

    items: list[EvidenceItem] = []
    collection_started_at: datetime | None = None
    collection_completed_at: datetime | None = None
    missing_sources: list[str] = []

    def items_by_source(self, source: EvidenceSource) -> list[EvidenceItem]:
        return [item for item in self.items if item.source == source]

    def items_by_topic(self, topic: str) -> list[EvidenceItem]:
        return [item for item in self.items if item.topic == topic]


# --- Intent ---


class IntentCandidate(BaseModel):
    """Typed operational intent derived from user input."""

    intent_type: str
    confidence: float
    raw_input: str
    normalized_description: str


# Type alias for Playbook.supports() and PlaybookRegistry.match()
Intent = IntentCandidate


class IntentResult(BaseModel):
    """Output of IntentNormalizer."""

    candidates: list[IntentCandidate]
    selected: IntentCandidate | None = None
    needs_clarification: bool = False
    clarification_prompt: str | None = None


# --- Hypothesis ---


class Hypothesis(BaseModel):
    """Ranked probable cause with evidence references."""

    id: str
    description: str
    confidence_score: float
    severity: str
    evidence_refs: list[str]
    supporting_evidence: list[str] = []
    contradicting_evidence: list[str] = []
    elimination_reason: str | None = None
    eliminated: bool = False


class DiagnosisResult(BaseModel):
    """Output of ConvergeMode."""

    hypotheses: list[Hypothesis]
    leading_hypothesis: Hypothesis | None = None
    outcome: DiagnosisOutcome
    confidence: float
    evidence_contradictions: list[str] = []
    matched_playbook_id: str | None = None
    advisory_notes: list[str] = []


# --- Telemetry and Probe ---


class TelemetrySpec(BaseModel):
    """Specification for telemetry collection."""

    topics: list[str]
    commands: list[RouterCommandSpec]


class TelemetryRecord(BaseModel):
    """Single telemetry record."""

    topic: str
    raw_output: str
    parsed: dict | None = None
    collected_at: datetime


class ProbeSpec(BaseModel):
    """Specification for a probe (ping, traceroute, etc.)."""

    probe_type: str
    target: str
    count: int = 5
    timeout_seconds: int = 10
    source_interface: str | None = None


class ProbeResult(BaseModel):
    """Result of a probe execution."""

    spec: ProbeSpec
    success: bool
    packets_sent: int = 0
    packets_received: int = 0
    loss_percent: float = 100.0
    avg_latency_ms: float | None = None
    raw_output: str = ""


# --- Action Capsule Models ---


class TargetSelector(BaseModel):
    """Bounded object or selector for a capsule."""

    resource_path: str
    match_field: str
    match_value: str
    comment_tag: str | None = None


class Condition(BaseModel):
    """Precondition check for a capsule."""

    description: str
    check_command: RouterCommandSpec
    expected_pattern: str


class SnapshotSpec(BaseModel):
    """Targeted snapshot to capture before apply."""

    description: str
    command: RouterCommandSpec


class HealthCheck(BaseModel):
    """Post-apply health check."""

    description: str
    check_command: RouterCommandSpec
    success_pattern: str
    failure_pattern: str | None = None
    timeout_seconds: int = 15


class CapsuleDefinition(BaseModel):
    """Bounded operation unit with deterministic inverse."""

    id: str
    summary: str
    target_selector: TargetSelector
    preconditions: list[Condition] = []
    before_snapshots: list[SnapshotSpec] = []
    commands: list[RouterCommandSpec]
    post_checks: list[HealthCheck]
    inverse_steps: list[RouterCommandSpec]
    connectivity_impact: ConnectivityImpact = ConnectivityImpact.NONE
    max_disconnect_seconds: int | None = None
    risk_level: RiskLevel = RiskLevel.LOW

    @model_validator(mode="after")
    def validate_max_disconnect_seconds(self) -> "CapsuleDefinition":
        if self.connectivity_impact == ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT:
            if self.max_disconnect_seconds is None:
                msg = (
                    "max_disconnect_seconds required when "
                    "connectivity_impact is EXPECTED_TRANSIENT_DISCONNECT"
                )
                raise ValueError(msg)
        return self


# --- Action Plan ---


class ActionPlan(BaseModel):
    """Ordered sequence of Action Capsules with plan_hash and expiry."""

    id: str
    session_id: str
    playbook_id: str
    capsules: list[CapsuleDefinition]
    diagnosis_summary: str
    risk_level: RiskLevel
    target_router_fingerprint: str
    requires_approval: bool = True
    created_at: datetime
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_action_plan(self) -> "ActionPlan":
        """Reject non-executable capsules; verify target_router_fingerprint is set."""
        if not self.target_router_fingerprint or self.target_router_fingerprint == "unknown":
            raise ValueError("target_router_fingerprint must be set and non-empty")
        for cap in self.capsules:
            if cap.connectivity_impact in (
                ConnectivityImpact.MANAGEMENT_PATH_CHANGE,
                ConnectivityImpact.UNSAFE_UNKNOWN,
            ):
                raise ValueError(
                    f"Capsule {cap.id} has non-executable connectivity_impact "
                    f"{cap.connectivity_impact.value} (advisory-only in beta)"
                )
        return self

    @computed_field
    @property
    def plan_hash(self) -> str:
        return hashlib.sha256(
            self.model_dump_json(exclude={"created_at", "plan_hash"}).encode()
        ).hexdigest()


class PreflightResult(BaseModel):
    """Result of preflight drift check."""

    passed: bool
    snapshot_mismatches: list[str] = []
    identity_verified: bool = True
    details: str | None = None


class RollbackPlan(BaseModel):
    """Inverse capsules in reverse order plus recovery capsules."""

    plan_id: str
    inverse_capsules: list[CapsuleDefinition]
    recovery_capsules: list[CapsuleDefinition] = []
    estimated_duration_seconds: int | None = None
    notes: str | None = None


# --- Approval ---


class ApprovalTicket(BaseModel):
    """Binds approval to plan_hash, router_fingerprint, and expiry."""

    id: str
    plan_hash: str
    router_fingerprint: str
    state: ApprovalState = ApprovalState.PENDING
    created_at: datetime
    expires_at: datetime
    approved_at: datetime | None = None
    approver: str | None = None
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def validate_expiry_after_created(self) -> "ApprovalTicket":
        """Expiry must be after created_at for a valid approval window."""
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be after created_at")
        return self

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at and self.state == ApprovalState.PENDING


# --- Execution ---


class CapsuleExecutionRecord(BaseModel):
    """Record of a single capsule execution."""

    capsule_id: str
    started_at: datetime
    completed_at: datetime | None = None
    commands_executed: list[RouterCommandResult] = []
    before_snapshot_results: list[RouterCommandResult] = []
    post_check_results: list[RouterCommandResult] = []
    outcome: ExecutionOutcome | None = None
    error: str | None = None


class ExecutionResult(BaseModel):
    """Result of plan execution."""

    plan_id: str
    capsule_records: list[CapsuleExecutionRecord] = []
    outcome: ExecutionOutcome
    completed_at: datetime | None = None
    error: str | None = None


class ReconnectResult(BaseModel):
    """Result of reconnect attempt."""

    outcome: ReconnectOutcome
    attempts: int
    elapsed_seconds: float
    identity_match: bool | None = None
    error: str | None = None


class RecoveryResult(BaseModel):
    """Result of rollback execution."""

    outcome: RecoveryOutcome
    inverse_steps_executed: int
    inverse_steps_total: int
    failed_step: str | None = None
    error: str | None = None


# --- Advisory (defined before SessionContext for reference) ---


class AdvisoryResult(BaseModel):
    """Output when no playbook matches or confidence is low."""

    session_id: str
    probable_causes: list[Hypothesis]
    confidence: float
    anomaly_notes: list[str] = []
    evidence_summary: list[str] = []
    manual_steps: list[str] = []
    reason: str
    created_at: datetime


# --- Playbook Manifest ---


class PlaybookManifest(BaseModel):
    """Playbook metadata for registry and matching."""

    id: str
    name: str
    domain: str
    supported_intents: list[str]
    risk_class: RiskLevel
    requires_approval: bool = True
    default_confidence_threshold: float = 0.80
    max_plan_risk: RiskLevel = RiskLevel.MEDIUM
    evidence_policy: str


# --- Session Context ---


class SessionContext(BaseModel):
    """Session state across the full flow."""

    id: str
    phase: FlowPhase = FlowPhase.EXPLORE
    problem_description: str
    router_host: str | None = None
    router_port: int | None = None
    router_identity: RouterIdentity | None = None
    intent: IntentResult | None = None
    evidence: EvidenceBundle = EvidenceBundle()
    hypotheses: list[Hypothesis] = []
    diagnosis: DiagnosisResult | None = None
    plan: ActionPlan | None = None
    approval: ApprovalTicket | None = None
    execution: ExecutionResult | None = None
    reconnect: ReconnectResult | None = None
    recovery: RecoveryResult | None = None
    advisory_result: AdvisoryResult | None = None
    created_at: datetime
    updated_at: datetime
    explore_iterations: int = 0
    max_explore_iterations: int = 3


# --- Audit ---


class AuditEntry(BaseModel):
    """Immutable ledger record."""

    id: str
    session_id: str
    timestamp: datetime
    phase: FlowPhase
    action: str
    inputs: dict | None = None
    outputs: dict | None = None
    outcome: str | None = None
    error: str | None = None


# AdvisoryResult defined above (before SessionContext)
