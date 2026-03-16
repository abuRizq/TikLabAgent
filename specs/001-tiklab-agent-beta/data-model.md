# Data Model: TikLabAgent Beta

**Branch**: `001-tiklab-agent-beta` | **Date**: 2026-03-15  
**Input**: `specs/001-tiklab-agent-beta/spec.md`, `docs/OPERATING_MODEL.md` §7–§11

All entities are Pydantic v2 `BaseModel` subclasses (constitution Principle VIII). Protocols define system boundaries; concrete classes implement domain logic. All command emission uses `RouterCommandSpec` (constitution Principle VI).

## 1. Enums

```python
# src/tiklab_agent/domain/enums.py

from enum import StrEnum


class FlowPhase(StrEnum):
    EXPLORE = "explore"
    CONVERGE = "converge"
    PENDING_APPROVAL = "pending_approval"
    ACT = "act"
    RECONNECT_PENDING = "reconnect_pending"
    RECOVER = "recover"
    ADVISORY = "advisory"


class ConnectivityImpact(StrEnum):
    NONE = "none"
    EXPECTED_TRANSIENT_DISCONNECT = "expected_transient_disconnect"
    MANAGEMENT_PATH_CHANGE = "management_path_change"
    UNSAFE_UNKNOWN = "unsafe_unknown"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DiagnosisOutcome(StrEnum):
    PLAN_READY = "plan_ready"
    ADVISORY_ONLY = "advisory_only"


class ApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    INVALIDATED = "invalidated"


class ExecutionOutcome(StrEnum):
    SUCCESS = "success"
    POST_CHECK_FAILED = "post_check_failed"
    CRITICAL_FAILURE = "critical_failure"
    DISCONNECT = "disconnect"


class ReconnectOutcome(StrEnum):
    RECONNECTED_VERIFIED = "reconnected_verified"
    RECONNECTED_IDENTITY_MISMATCH = "reconnected_identity_mismatch"
    RECONNECTED_CHECK_FAILED = "reconnected_check_failed"
    TIMEOUT = "timeout"


class RecoveryOutcome(StrEnum):
    RECOVERED = "recovered"
    PARTIAL_RECOVERY = "partial_recovery"
    RECOVERY_FAILED = "recovery_failed"


class EvidenceSource(StrEnum):
    CONFIG_EXPORT = "config_export"
    TELEMETRY = "telemetry"
    PROBE = "probe"
    LOG = "log"
    COMMAND_OUTPUT = "command_output"
```

## 2. Command and Identity Models

```python
# src/tiklab_agent/domain/commands.py

from pydantic import BaseModel


class RouterCommandSpec(BaseModel):
    command: str
    expected_output_pattern: str | None = None
    timeout_seconds: int = 30
    error_patterns: list[str] = []
    comment: str | None = None


class RouterCommandResult(BaseModel):
    command: RouterCommandSpec
    raw_output: str
    success: bool
    error_message: str | None = None
    elapsed_ms: int
```

```python
# src/tiklab_agent/domain/identity.py

from pydantic import BaseModel, computed_field
import hashlib


class RouterIdentity(BaseModel):
    identity: str
    serial_number: str | None = None
    board_name: str | None = None
    version: str
    architecture: str | None = None

    @computed_field
    @property
    def fingerprint(self) -> str:
        data = f"{self.identity}:{self.serial_number}:{self.board_name}:{self.version}"
        return hashlib.sha256(data.encode()).hexdigest()
```

## 3. Flow Input and Output Models

```python
# src/tiklab_agent/domain/models.py (flow section)

from datetime import datetime
from pydantic import BaseModel
from .enums import FlowPhase, DiagnosisOutcome


class ProblemInput(BaseModel):
    description: str
    router_host: str | None = None
    router_port: int | None = None
    operator: str = "local"


class ConvergeResult(BaseModel):
    outcome: DiagnosisOutcome
    next_phase: FlowPhase
    contradictions_found: bool = False
    matched_playbook_id: str | None = None
    confidence: float = 0.0
    reason: str | None = None
```

## 4. Log Entry Model

```python
# src/tiklab_agent/domain/models.py (log section)

class LogEntry(BaseModel):
    timestamp: datetime
    topic: str
    message: str
    level: str | None = None
```

## 5. Evidence Models

```python
# src/tiklab_agent/domain/models.py (evidence section)

from .enums import EvidenceSource


class EvidenceItem(BaseModel):
    id: str
    source: EvidenceSource
    topic: str
    raw_output: str
    collected_at: datetime
    collection_method: str
    structured_data: dict | None = None
    error: str | None = None


class EvidenceBundle(BaseModel):
    items: list[EvidenceItem] = []
    collection_started_at: datetime | None = None
    collection_completed_at: datetime | None = None
    missing_sources: list[str] = []

    def items_by_source(self, source: EvidenceSource) -> list[EvidenceItem]:
        return [item for item in self.items if item.source == source]

    def items_by_topic(self, topic: str) -> list[EvidenceItem]:
        return [item for item in self.items if item.topic == topic]
```

## 6. Intent Model

```python
# src/tiklab_agent/domain/models.py (intent section)

class IntentCandidate(BaseModel):
    intent_type: str
    confidence: float
    raw_input: str
    normalized_description: str


# Type alias for Playbook.supports() and PlaybookRegistry.match()
Intent = IntentCandidate

class IntentResult(BaseModel):
    candidates: list[IntentCandidate]
    selected: IntentCandidate | None = None
    needs_clarification: bool = False
    clarification_prompt: str | None = None
```

## 7. Hypothesis Models

```python
# src/tiklab_agent/domain/models.py (hypothesis section)

class Hypothesis(BaseModel):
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
    hypotheses: list[Hypothesis]
    leading_hypothesis: Hypothesis | None = None
    outcome: DiagnosisOutcome
    confidence: float
    evidence_contradictions: list[str] = []
    matched_playbook_id: str | None = None
    advisory_notes: list[str] = []
```

## 8. Telemetry and Probe Models

```python
# src/tiklab_agent/domain/models.py (telemetry section)

class TelemetrySpec(BaseModel):
    topics: list[str]
    commands: list[RouterCommandSpec]


class TelemetryRecord(BaseModel):
    topic: str
    raw_output: str
    parsed: dict | None = None
    collected_at: datetime


class ProbeSpec(BaseModel):
    probe_type: str  # "ping", "traceroute", "dns", "tcp_connect"
    target: str
    count: int = 5
    timeout_seconds: int = 10
    source_interface: str | None = None


class ProbeResult(BaseModel):
    spec: ProbeSpec
    success: bool
    packets_sent: int = 0
    packets_received: int = 0
    loss_percent: float = 100.0
    avg_latency_ms: float | None = None
    raw_output: str = ""
```

## 9. Action Capsule Models

```python
# src/tiklab_agent/domain/models.py (capsule section)

from .commands import RouterCommandSpec
from .enums import ConnectivityImpact, RiskLevel


class TargetSelector(BaseModel):
    resource_path: str
    match_field: str
    match_value: str
    comment_tag: str | None = None


class Condition(BaseModel):
    description: str
    check_command: RouterCommandSpec
    expected_pattern: str


class SnapshotSpec(BaseModel):
    description: str
    command: RouterCommandSpec


class HealthCheck(BaseModel):
    description: str
    check_command: RouterCommandSpec
    success_pattern: str
    failure_pattern: str | None = None
    timeout_seconds: int = 15


class CapsuleDefinition(BaseModel):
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
```

## 10. Action Plan Models

```python
# src/tiklab_agent/domain/models.py (plan section)

import hashlib


class ActionPlan(BaseModel):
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

    @computed_field
    @property
    def plan_hash(self) -> str:
        return hashlib.sha256(
            self.model_dump_json(exclude={"created_at"}).encode()
        ).hexdigest()


class PreflightResult(BaseModel):
    passed: bool
    snapshot_mismatches: list[str] = []
    identity_verified: bool = True
    details: str | None = None


class RollbackPlan(BaseModel):
    plan_id: str
    inverse_capsules: list[CapsuleDefinition]
    recovery_capsules: list[CapsuleDefinition] = []
    estimated_duration_seconds: int | None = None
    notes: str | None = None
```

## 11. Approval Models

```python
# src/tiklab_agent/domain/models.py (approval section)

class ApprovalTicket(BaseModel):
    id: str
    plan_hash: str
    router_fingerprint: str
    state: ApprovalState = ApprovalState.PENDING
    created_at: datetime
    expires_at: datetime
    approved_at: datetime | None = None
    approver: str | None = None
    rejection_reason: str | None = None

    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at and self.state == ApprovalState.PENDING
```

## 12. Execution Models

```python
# src/tiklab_agent/domain/models.py (execution section)

class CapsuleExecutionRecord(BaseModel):
    capsule_id: str
    started_at: datetime
    completed_at: datetime | None = None
    commands_executed: list[RouterCommandResult] = []
    before_snapshot_results: list[RouterCommandResult] = []
    post_check_results: list[RouterCommandResult] = []
    outcome: ExecutionOutcome | None = None
    error: str | None = None


class ExecutionResult(BaseModel):
    plan_id: str
    capsule_records: list[CapsuleExecutionRecord] = []
    outcome: ExecutionOutcome
    completed_at: datetime | None = None
    error: str | None = None


class ReconnectResult(BaseModel):
    outcome: ReconnectOutcome
    attempts: int
    elapsed_seconds: float
    identity_match: bool | None = None
    error: str | None = None


class RecoveryResult(BaseModel):
    outcome: RecoveryOutcome
    inverse_steps_executed: int
    inverse_steps_total: int
    failed_step: str | None = None
    error: str | None = None
```

## 13. Playbook Manifest

```python
# src/tiklab_agent/domain/models.py (playbook section)

class PlaybookManifest(BaseModel):
    id: str
    name: str
    domain: str
    supported_intents: list[str]
    risk_class: RiskLevel
    requires_approval: bool = True
    default_confidence_threshold: float = 0.80
    max_plan_risk: RiskLevel = RiskLevel.MEDIUM
    evidence_policy: str
```

## 14. Session Context

```python
# src/tiklab_agent/domain/models.py (session section)

class SessionContext(BaseModel):
    id: str
    phase: FlowPhase = FlowPhase.EXPLORE
    problem_description: str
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
    created_at: datetime
    updated_at: datetime
    explore_iterations: int = 0
    max_explore_iterations: int = 3
```

## 15. Audit Models

```python
# src/tiklab_agent/domain/models.py (audit section)

class AuditEntry(BaseModel):
    id: str
    session_id: str
    timestamp: datetime
    phase: FlowPhase
    action: str
    inputs: dict | None = None
    outputs: dict | None = None
    outcome: str | None = None
    error: str | None = None
```

## 16. Advisory Models

```python
# src/tiklab_agent/domain/models.py (advisory section)

class AdvisoryResult(BaseModel):
    session_id: str
    probable_causes: list[Hypothesis]
    confidence: float
    anomaly_notes: list[str] = []
    evidence_summary: list[str] = []
    manual_steps: list[str] = []
    reason: str  # why advisory instead of execution
    created_at: datetime
```

## 17. Configuration

```python
# src/tiklab_agent/config.py

from pydantic_settings import BaseSettings


class RouterConnection(BaseModel):
    host: str
    port: int = 22
    username: str = "admin"
    password: str = ""
    ssh_key_path: str | None = None
    connect_timeout: int = 10


class AgentSettings(BaseSettings):
    model_config = {"env_prefix": "TIKLAB_"}

    router: RouterConnection
    llm_model: str = "openai:gpt-4o"
    llm_api_key: str = ""
    approval_expiry_seconds: int = 600
    max_explore_iterations: int = 3
    default_confidence_threshold: float = 0.80
    reconnect_timeout_seconds: int = 60
    db_path: str = "tiklab_agent.db"
    artifacts_dir: str = "artifacts"
    host: str = "127.0.0.1"
    port: int = 8400
    debug: bool = False
```

## 18. SQLite Schema

```sql
-- Applied at startup by store/sqlite.py

CREATE TABLE IF NOT EXISTS audit_entries (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    phase TEXT NOT NULL,
    action TEXT NOT NULL,
    inputs TEXT,       -- JSON
    outputs TEXT,      -- JSON
    outcome TEXT,
    error TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_entries(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_entries(timestamp);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    problem_description TEXT NOT NULL,
    phase TEXT NOT NULL,
    context TEXT NOT NULL,  -- JSON serialized SessionContext
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    artifact_type TEXT NOT NULL,  -- "export_baseline", "backup", "snapshot", "evidence"
    file_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_session ON artifacts(session_id);
```

## Entity Relationship Summary

```text
SessionContext (1) ─── (1) IntentResult
       │                      │
       │                      └── (N) IntentCandidate
       │
       ├── (1) EvidenceBundle ─── (N) EvidenceItem
       │
       ├── (N) Hypothesis
       │
       ├── (0..1) DiagnosisResult
       │
       ├── (0..1) ActionPlan ─── (N) CapsuleDefinition
       │                               ├── (1) TargetSelector
       │                               ├── (N) Condition
       │                               ├── (N) SnapshotSpec
       │                               ├── (N) RouterCommandSpec
       │                               └── (N) HealthCheck
       │
       ├── (0..1) ApprovalTicket
       │
       ├── (0..1) ExecutionResult ─── (N) CapsuleExecutionRecord
       │                                    └── (N) RouterCommandResult
       │
       ├── (0..1) ReconnectResult
       │
       ├── (0..1) RecoveryResult
       │
       └── (0..1) RouterIdentity

AuditEntry (N) ─── (1) Session (by session_id)
```
