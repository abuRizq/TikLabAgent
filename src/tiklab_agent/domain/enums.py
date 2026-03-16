"""Flow phases, connectivity impact, risk levels, and evidence sources."""

from enum import StrEnum


class FlowPhase(StrEnum):
    """Current phase of the dynamic flow engine."""

    EXPLORE = "explore"
    CONVERGE = "converge"
    PENDING_APPROVAL = "pending_approval"
    ACT = "act"
    RECONNECT_PENDING = "reconnect_pending"
    RECOVER = "recover"
    ADVISORY = "advisory"


class ConnectivityImpact(StrEnum):
    """Connectivity impact class of an action capsule."""

    NONE = "none"
    EXPECTED_TRANSIENT_DISCONNECT = "expected_transient_disconnect"
    MANAGEMENT_PATH_CHANGE = "management_path_change"
    UNSAFE_UNKNOWN = "unsafe_unknown"


class RiskLevel(StrEnum):
    """Risk classification for plans and capsules."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DiagnosisOutcome(StrEnum):
    """Outcome of diagnosis convergence."""

    PLAN_READY = "plan_ready"
    ADVISORY_ONLY = "advisory_only"


class ApprovalState(StrEnum):
    """State of an approval ticket."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    INVALIDATED = "invalidated"


class ExecutionOutcome(StrEnum):
    """Outcome of capsule or plan execution."""

    SUCCESS = "success"
    POST_CHECK_FAILED = "post_check_failed"
    CRITICAL_FAILURE = "critical_failure"
    DISCONNECT = "disconnect"


class ReconnectOutcome(StrEnum):
    """Outcome of reconnect attempt."""

    RECONNECTED_VERIFIED = "reconnected_verified"
    RECONNECTED_IDENTITY_MISMATCH = "reconnected_identity_mismatch"
    RECONNECTED_CHECK_FAILED = "reconnected_check_failed"
    TIMEOUT = "timeout"


class RecoveryOutcome(StrEnum):
    """Outcome of rollback/recovery."""

    RECOVERED = "recovered"
    PARTIAL_RECOVERY = "partial_recovery"
    RECOVERY_FAILED = "recovery_failed"


class EvidenceSource(StrEnum):
    """Source of evidence in the bundle."""

    CONFIG_EXPORT = "config_export"
    TELEMETRY = "telemetry"
    PROBE = "probe"
    LOG = "log"
    COMMAND_OUTPUT = "command_output"
