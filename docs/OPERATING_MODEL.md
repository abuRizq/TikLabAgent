# TikLabAgent - Product Operating Model (PRD)

## 1. Product Definition

**Product Name:** TikLabAgent  
**Category:** Autonomous RouterOS Operations Agent  
**Operating Principle:** Dynamic Flow  
**Beta Goal:** Diagnose RouterOS operational issues, including unusual or unsupported cases, from multi-source evidence, then propose or execute safe, human-approved Action Plans composed of bounded Action Capsules only when a supported, reviewable intervention exists, with reconnect-aware monitoring, deterministic rollback when connectivity returns, or advisory/operator escalation when it does not.

**Core Thesis:**  
TikLabAgent is not a command assistant or a general automation shell. It is an autonomous operating entity that works as a Dynamic Flow Engine: it gathers evidence, generates competing hypotheses, converges on the most probable cause, and may surface novel or unsupported diagnoses, then acts only through safe, reviewable, pre-modeled operations.

### Beta Implementation Baseline

- Runtime: Python 3.13+
- API and local operator surface: FastAPI
- Domain contracts and settings: Pydantic v2
- Reasoning layer: PydanticAI with strictly typed outputs
- Primary RouterOS transport in beta: async Scrapli over SSH/CLI
- Durable truth store: SQLite plus local filesystem artifacts
- Knowledge retrieval in beta: none
- Config review model in beta: Action Plan review built from Action Capsules and targeted snapshots, not whole-router semantic diff

**Implementation Rule:**  
AI may reason, summarize, rank, and recommend, but deterministic code owns state transitions, plan compilation, approval enforcement, execution, reconnect handling, health checks, and rollback.

## 2. Product Philosophy

The model is not a rigid linear pipeline but a field-constrained operating loop:

- Phases define boundaries that prevent force scattering.
- The agent may return to evidence collection when contradictions appear.
- Maximum rigor applies when moving from diagnosis into execution.
- Diagnosis remains open-world even when execution remains closed-world.
- Beta favors narrow, explicit, reversible operations over broad config understanding.

**Design Rule:**  
*Think freely, validate aggressively, act narrowly, reconnect deliberately, recover honestly.*

## 3. Dynamic Flow Model

```mermaid
flowchart LR
UserProblem --> IntentField
IntentField --> EvidenceField
EvidenceField --> HypothesisCollider
HypothesisCollider --> ConstraintField
ConstraintField -->|supportedAndPlanReady| PendingApproval
ConstraintField -->|diagnosedButUnsupportedNovelLowConfidenceOrHighRisk| AdvisoryMode
PendingApproval -->|approvedAndPreflightClean| ActionLane
PendingApproval -->|rejectedExpiredOrDrifted| AdvisoryMode
ActionLane -->|checksPass| AuditLedger
ActionLane -->|checksFail| RecoveryOrbit
ActionLane -->|expectedTransientDisconnect| ReconnectPending
ReconnectPending -->|reconnectedAndValidated| ActionLane
ReconnectPending -->|reconnectedButChecksFail| RecoveryOrbit
ReconnectPending -->|timeoutOrIdentityMismatch| AdvisoryMode
RecoveryOrbit --> AuditLedger
```

## 4. Operating Modes and Execution States

### ExploreMode

Free exploration phase.

- Understands the user's problem description.
- Gathers evidence from config, telemetry, sessions, routes, counters, logs, and probes.
- May inspect signals outside any currently suspected playbook when observations do not fit known patterns.
- Performs no modifications.
- Can loop back to collect more evidence when contradictions appear.

### ConvergeMode

Convergence phase.

- Builds competing hypotheses.
- Eliminates weak hypotheses.
- Computes structured confidence scores.
- May reach `DiagnosisReady` without reaching `PlanReady`.
- Decides whether the case becomes `PlanReady` or `AdvisoryResult`.
- Produces an `ActionPlan` only when execution eligibility is fully satisfied.

### PendingApproval

Human review checkpoint between diagnosis and execution.

- Receives a fully compiled `ActionPlan`.
- Shows exact capsules, commands, inverse steps, reconnect expectations, and risks.
- Binds approval to `plan_hash`, `router_fingerprint`, and short expiry.
- Performs no mutations.
- Transitions to `ActMode` only after approval and a clean preflight drift check.

### ActMode

Bounded intervention phase.

- No free-form commands.
- Plans built only from Action Capsules.
- Execution starts immediately after valid approval.
- Each capsule is applied stepwise with preconditions, targeted snapshots, and post-checks.
- Every intervention must be measurable and reversible.

### ReconnectPending

Expected transient disconnect window.

- Used only when a capsule explicitly declares planned temporary loss of management connectivity.
- Waits for reconnect within a declared time window.
- Verifies router identity before execution continues.
- Escalates to operator intervention if reconnect times out or identity cannot be confirmed.

### RecoverMode

Recovery phase.

- Activates when post-checks fail after a verified session is available.
- Applies inverse steps in reverse order.
- May run playbook-defined recovery capsules if inverse steps alone are insufficient.
- Uses binary backup restore only as a same-device, operator-approved emergency option.

### AdvisoryMode

Advisory-only phase.

- Used when confidence is low.
- Or when the problem is out of beta scope.
- Or when the proposed intervention is high-risk.
- Or when no bounded capsule set can express the likely fix safely.
- Or when reconnect times out and safe automated recovery cannot be guaranteed.
- Outputs analysis, probable causes, anomaly notes, evidence, and safe manual steps instead of execution.

## 5. State Machine

```mermaid
stateDiagram-v2
[*] --> ExploreMode
ExploreMode --> ConvergeMode: sufficientEvidence
ConvergeMode --> ExploreMode: conflictingEvidence
ConvergeMode --> PendingApproval: supportedPlanReady
ConvergeMode --> AdvisoryMode: diagnosedButUnsupportedNovelOrLowConfidence
PendingApproval --> ActMode: approvedAndPreflightClean
PendingApproval --> ConvergeMode: approvalExpiredOrDriftDetected
PendingApproval --> [*]: rejected
ActMode --> ReconnectPending: expectedTransientDisconnect
ActMode --> RecoverMode: postCheckFailed
ActMode --> [*]: success
ReconnectPending --> ActMode: reconnectedAndIdentityVerified
ReconnectPending --> RecoverMode: reconnectedButValidationFailed
ReconnectPending --> AdvisoryMode: reconnectTimeoutOrIdentityMismatch
RecoverMode --> AdvisoryMode: partialRecovery
RecoverMode --> [*]: recovered
AdvisoryMode --> [*]
```

## 6. Core System Modules

Suggested Python package layout:

- `src/tiklab_agent/app.py`
- `src/tiklab_agent/config.py`
- `src/tiklab_agent/domain/`
- `src/tiklab_agent/flow/`
- `src/tiklab_agent/reasoning/`
- `src/tiklab_agent/routeros/`
- `src/tiklab_agent/evidence/`
- `src/tiklab_agent/playbooks/`
- `src/tiklab_agent/actions/`
- `src/tiklab_agent/planning/`
- `src/tiklab_agent/approval/`
- `src/tiklab_agent/execution/`
- `src/tiklab_agent/health/`
- `src/tiklab_agent/rollback/`
- `src/tiklab_agent/review/`
- `src/tiklab_agent/store/`
- `src/tiklab_agent/audit/`
- `src/tiklab_agent/cli/`
- `tests/`

## 7. Core Runtime Types

### DynamicFlowEngine

Central engine that coordinates transitions between Explore, Converge, PendingApproval, Act, ReconnectPending, Recover, and Advisory.

### SessionContext

Holds session state: problem description, router connection, collected evidence, hypotheses, proposed plan, approval ticket, router fingerprint, reconnect contract, and execution log.

Implemented as a Pydantic v2 model family, not ad-hoc dictionaries.

### IntentNormalizer

Converts natural-language user input into an Operational Intent (e.g., internet unstable, load balancing broken, hotspot login failing, user access misconfigured).

Implemented as a PydanticAI-backed reasoning component with typed output validation.

### EvidenceCollector

Primary evidence aggregator. Does not rely on logs alone.

### TelemetryCollector

Collects interface status, packet counters, errors, route status, NAT/firewall state, queue stats, and session counts.

### ProbeRunner

Runs targeted probes: ping, latency sampling, packet loss sampling, gateway reachability, service reachability.

### RouterGateway

Unified boundary for RouterOS access used by the flow engine and playbooks.

### ScrapliRouterGateway

Primary async SSH/CLI transport for exports, commands, probes, logs, and reconnect-aware session recovery in beta.

### HypothesisCollider

Generates competing hypotheses and tests them against evidence until the strongest remain.

### HypothesisRanker

Ranks probable causes with confidence, severity, and evidence weight.

Implemented as a constrained PydanticAI reasoning component that ranks structured hypotheses rather than generating free-form action text.

### ConstraintField

Safety layer that defines what may be touched, what may not, whether the situation is eligible for execution, and when to switch to AdvisoryMode without degrading a valid diagnosis into a forced plan.

### PlaybookRegistry

Registry of all supported Playbooks in beta.

### PlanCompiler

Compiles diagnosis output into an `ActionPlan` built from Action Capsules.

### PlanReviewBuilder

Produces operator-facing review artifacts from exact capsule operations, targeted snapshots, inverse steps, and reconnect expectations.

### IntentAgent

Reasoning agent responsible for converting user language into typed intent candidates.

### HypothesisAgent

Reasoning agent responsible for evidence-aware hypothesis ranking.

### AdvisoryAgent

Reasoning agent responsible for operator-facing advisory output when the case is unsupported, novel, low-confidence, high-risk, or execution-unknown.

### ApprovalController

Manages `PendingApproval`, approval expiry, plan binding, reject, and execution trigger.

### SafeExecutor

Executes the plan step-by-step in a safe, monitored order.

### ReconnectController

Manages reconnect windows, identity verification, and execution continuation after expected transient disconnects.

### HealthCheckEngine

Verifies the effect of changes immediately after execution.

### RollbackOrchestrator

Orchestrates rollback according to a defined hierarchy.

### AuditLedger

Records evidence, decisions, review artifacts, approvals, commands, reconnect outcomes, check results, and rollback outcomes.

## 8. Suggested Core Interfaces

```python
from typing import Protocol


class DynamicFlowEngine(Protocol):
    async def start_session(self, input: ProblemInput) -> SessionContext: ...
    async def explore(self, ctx: SessionContext) -> None: ...
    async def converge(self, ctx: SessionContext) -> ConvergeResult: ...
    async def await_approval(self, ctx: SessionContext) -> ApprovalState: ...
    async def execute(self, ctx: SessionContext) -> ExecutionResult: ...
    async def reconnect(self, ctx: SessionContext) -> ReconnectResult: ...
    async def recover(self, ctx: SessionContext) -> RecoveryResult: ...
```

```python
class Playbook(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def domain(self) -> str: ...

    def supports(self, intent: Intent) -> bool: ...
    async def collect_evidence(self, ctx: SessionContext) -> EvidenceBundle: ...
    async def diagnose(self, ctx: SessionContext) -> DiagnosisResult: ...
    async def build_plan(self, ctx: SessionContext) -> ActionPlan: ...
    def validate_plan(self, plan: ActionPlan) -> None: ...
    def preflight(self, ctx: SessionContext, plan: ActionPlan) -> PreflightResult: ...
    def health_checks(self, plan: ActionPlan) -> list[HealthCheck]: ...
    def rollback_plan(self, plan: ActionPlan) -> RollbackPlan: ...
```

```python
class ActionCapsule(Protocol):
    @property
    def id(self) -> str: ...

    def summary(self) -> str: ...
    def target_selector(self) -> TargetSelector: ...
    def preconditions(self) -> list[Condition]: ...
    def before_snapshots(self) -> list[SnapshotSpec]: ...
    def apply(self) -> list[RouterCommandSpec]: ...
    def post_checks(self) -> list[HealthCheck]: ...
    def inverse(self) -> list[RouterCommandSpec]: ...
    def connectivity_impact(self) -> ConnectivityImpact: ...
    def max_disconnect_seconds(self) -> int | None: ...
    def risk_level(self) -> RiskLevel: ...
```

```python
class RouterGateway(Protocol):
    async def run(self, command: RouterCommandSpec) -> RouterCommandResult: ...
    async def run_many(self, commands: list[RouterCommandSpec]) -> list[RouterCommandResult]: ...
    async def export_compact(self) -> str: ...
    async def fetch_logs(self, limit: int = 200) -> list[LogEntry]: ...
    async def collect_telemetry(self, spec: TelemetrySpec) -> list[TelemetryRecord]: ...
    async def probe(self, spec: ProbeSpec) -> ProbeResult: ...
    async def fetch_identity(self) -> RouterIdentity: ...
    async def wait_for_reconnect(self, timeout_s: int) -> bool: ...
```

## 9. Playbook Anatomy

A Playbook in this model is not a rigid script but a bounded intelligent unit. Each Playbook must define:

- PlaybookManifest
- IntentMatchers
- EvidenceRequirements
- Detectors
- HypothesisRules
- EligibilityRules
- Invariants
- ActionCapsules
- TargetSelectors
- ReconnectPolicy
- HealthChecks
- RollbackPlan
- EscalationPolicy
- AdvisoryTemplate

In Python, each playbook should be implemented as a typed module or class that returns Pydantic models and structured command specs, not raw free-form command strings.

## 10. Playbook Manifest Shape

```python
from pydantic import BaseModel


class PlaybookManifest(BaseModel):
    id: str
    name: str
    domain: str
    supported_intents: list[str]
    risk_class: str
    requires_approval: bool = True
    default_confidence_threshold: float = 0.80
    max_plan_risk: str = "medium"
    evidence_policy: str
```

## 11. Action Capsule Anatomy

Each ActionCapsule must be small, clear, reversible, and self-describing.

Each capsule should emit structured `RouterCommandSpec` objects so review, approval display, execution, reconnect handling, and rollback remain transport-agnostic.

Beta does not attempt to understand the whole router via a general semantic diff. Instead, execution is built from explicit operations with known targets and known inverse steps.

Action Capsules constrain execution, not investigation. They are chosen only after diagnosis converges enough to justify a bounded intervention. If no safe capsule set fits the likely cause, the system should preserve the diagnosis and remain advisory-only rather than force-fit the case into an existing playbook.

**Logical structure:**

- `id`
- `summary`
- `target_selector`
- `preconditions`
- `before_snapshots`
- `commands`
- `post_checks`
- `inverse_steps`
- `connectivity_impact`
- `max_disconnect_seconds`
- `risk_level`

**Example capsules:**

- `AddMangleRule(chain, action, matcher, comment)`
- `UpdateRouteDistance(route_selector, gateway, distance)`
- `InsertFirewallRule(rule_selector, place_before, matcher, action)`
- `RepairHotspotProfile(profile_name, local_address, address_pool)`
- `AssignExistingUserToGroup(username, group_name)`

**Beta rule:**

- Every executable capsule must have a deterministic inverse.
- Every executable capsule must target a bounded object or selector.
- Lack of a matching capsule must suppress execution, not suppress diagnosis.
- Capsules that require broad raw-text config comparison are out of scope for beta.

## 12. Beta Priority Domains

Beta scope should feel intentionally narrow, important, and trustworthy.

It should focus on operational situations that are immediately visible to the user, painful when broken, and safe enough to validate and roll back with confidence.

### Connectivity Continuity

**User promise:** Keep multi-WAN traffic stable when balancing or failover behavior becomes inconsistent.

**Internal playbook:** `DualWanRepairPlaybook`

**Beta coverage:**

- PCC alignment and repair
- Failover readiness and route distance correction
- Mangle consistency checks
- NAT consistency checks
- Detection of asymmetric path drift
- Pre- and post-change traffic continuity validation

### Access Service Recovery

**User promise:** Restore hotspot service quickly when an existing captive access setup is broken.

**Internal playbook:** `HotspotRecoveryPlaybook`

**Beta coverage:**

- Existing hotspot repair
- Interface or bridge binding verification
- Gateway and profile consistency repair
- Baseline access policy verification
- Post-change service readiness validation

**Beta exclusions inside this domain:**

- Greenfield hotspot provisioning
- Large topology reshaping during hotspot setup

### Administrative Control Safety

**User promise:** Repair operator access problems without accidental lockout or uncontrolled privilege spread.

**Internal playbook:** `UserAccessRepairPlaybook`

**Beta coverage:**

- Existing user and group mapping repair
- Group assignment changes with lockout-risk checks
- Obvious privilege conflict detection
- Safe revocation of clearly incorrect access

**Beta exclusions inside this domain:**

- Broad user lifecycle automation
- Granular privilege architecture redesign

### Beta Inclusion Rule

A workflow belongs in beta only if all of the following are true:

- The user impact is immediate and operationally visible.
- The blast radius is bounded and reviewable.
- Success or failure can be confirmed quickly through health checks.
- Rollback can be deterministic and safe after reconnect.
- Any expected management disconnect is explicit, time-bounded, and verified.

Everything outside these boundaries should remain advisory-only until the domain proves operationally stable, but it may still be investigated and surfaced as a well-supported diagnosis.

## 13. Diagnostic and Eligibility Policy

Diagnosis does not rely on logs alone.

Diagnosis remains open-world in beta even though execution remains closed-world.

**Policy:**

- Logs are corroborating evidence only.
- Any remediation decision requires multi-source evidence.
- No single hypothesis is accepted when evidence conflicts.
- For issues like "pppoe disconnected," a single log is insufficient.
- The diagnostic path may inspect any router signals needed to explain the observed behavior, even before a supported playbook is confirmed.
- Playbook-specific signals become mandatory when evaluating whether a supported remediation path is eligible for execution.
- Live router state, targeted probes, and playbook rules are the only execution-critical truth sources in beta.
- Beta does not use RAG, Qdrant, or vector retrieval in the execution path.
- PydanticAI may summarize or rank evidence, but it may not bypass evidence requirements, invent unsupported execution paths, or force unfamiliar cases into the nearest available capsule set.

### Diagnosis Outcome Rule

A case may be considered `DiagnosisReady` even when it is not `PlanReady`.

- Multi-source evidence may support a likely cause strongly enough for operator review while still being unsafe or unsupported for execution.
- Novel, cross-domain, or partially understood failures should surface as first-class advisory diagnoses rather than being collapsed into weak playbook matches.
- Failure to produce an `ActionPlan` is not a diagnosis failure if the system can explain the likely problem, confidence, contradictions, and manual next steps honestly.

### Execution Eligibility Gate

A case may become `PlanReady` only if all of the following are true:

- A supported playbook is matched without force-fitting the diagnosis to available capsules.
- Required evidence for that playbook is complete.
- No unresolved evidence contradiction remains.
- `confidence_score >= 0.80` unless the playbook explicitly sets a higher threshold.
- Plan risk is within the playbook limit, default `medium`.
- Every capsule has deterministic inverse steps.
- Every capsule has defined post-checks.
- Any expected disconnect is explicitly declared by capsule contract.

Otherwise, the case must remain advisory-only even if the diagnosis itself is strong.

## 14. Approval Contract

`ConvergeMode` ends by producing an `ActionPlan`, not by starting execution.

Execution approval in beta is a single, explicit boundary:

- The system enters `PendingApproval` after `PlanReady`.
- Human approval is required before the first mutating command.
- Approval is bound to `plan_hash`, `router_fingerprint`, and an expiry window.
- A default approval expiry of 10 minutes is sufficient for beta unless the playbook requires a shorter window.
- On approval, the system performs a final preflight drift check before starting `ActMode`.
- If the targeted snapshots or router identity no longer match, approval is invalidated and the system returns to `ConvergeMode`.
- No additional approval prompts appear during `ActMode`.
- Any material plan change requires a newly compiled plan and a new approval.

## 15. Safety Contract

### Before Apply

- Capture export baseline for audit and emergency reference
- Create same-device emergency backup
- Capture targeted snapshots for every capsule selector
- Build an Action Plan review artifact from capsules, commands, inverse steps, and reconnect expectations
- Require human approval
- Bind approval to `plan_hash`, `router_fingerprint`, and expiry
- Verify eligibility and preflight drift immediately before the first mutating step
- Persist a run journal in SQLite before the first mutating step

### During Apply

- Stepwise execution by capsule
- One capsule or small deterministic batch at a time
- Re-check capsule preconditions before apply
- Record per-step command results, snapshot results, health outcomes, and rollback markers
- Treat unexpected disconnect as a critical failure
- For expected transient disconnect, move to `ReconnectPending` and do not continue mutating until reconnect succeeds
- Stop immediately on the first critical failure

### After Apply

- Connectivity checks
- Service checks
- Domain-specific checks
- Record results in `AuditLedger`
- Persist final artifacts, targeted snapshots, and execution outcomes for later review

## 16. Disconnect and Reconnect Policy

A disconnect during execution must be classified before apply, not explained after failure.

### Connectivity impact classes

- `none`: The capsule should not interrupt management connectivity.
- `expected_transient_disconnect`: Temporary loss of SSH/CLI is allowed and planned.
- `management_path_change`: The capsule changes management IP, interface, route, or service endpoint.
- `unsafe_unknown`: Connectivity impact cannot be bounded confidently.

### Beta rules

- Only `none` and `expected_transient_disconnect` are executable in beta.
- `management_path_change` is advisory-only in beta.
- `unsafe_unknown` is advisory-only in beta.
- Every capsule with `expected_transient_disconnect` must declare `max_disconnect_seconds`.
- The reconnect contract must include router identity verification before execution resumes.

### Runtime behavior

- If a planned transient disconnect occurs, the system enters `ReconnectPending`.
- During `ReconnectPending`, no new mutating step may start.
- The system attempts reconnect until `max_disconnect_seconds` expires.
- After reconnect, the system must verify that the same router was reached.
- If reconnect succeeds and post-checks pass, execution may continue.
- If reconnect succeeds but post-checks fail, `RecoverMode` begins.
- If reconnect times out or router identity cannot be verified, the system escalates to `AdvisoryMode` with operator intervention required.
- Beta does not promise blind rollback when the router does not return.

## 17. Rollback Policy

Rollback order:

1. Inverse action capsules for executed steps, in reverse order
2. Playbook-defined recovery capsules after a verified reconnect
3. Operator-approved binary backup restore on the same device

**Rules:**

- Rollback is attempted only when a verified session to the same router is available.
- `/system backup` is not the primary rollback mechanism; it is not portable and may be hardware-sensitive.
- Raw text section replay is not a beta rollback strategy.
- If the router does not return within the reconnect window, the outcome is operator intervention required, not successful rollback.

## 18. Review Surface

Beta does not require a full web app.

**Minimum sufficient:**

- Simple local review UI served by FastAPI
- Shows problem, evidence, leading hypothesis, plan, exact capsule operations, inverse steps, reconnect expectations, risks, and approval expiry
- Approve, reject, apply, and rollback actions
- Prefer server-rendered pages or lightweight progressive enhancement over a large SPA

## 19. Beta Boundaries

**In Scope:**

- Single RouterOS router
- Guided diagnosis
- Open-world anomaly surfacing in diagnosis
- Human-approved execution
- ActionCapsule-based interventions
- Reconnect-aware execution for bounded transient disconnects
- Dual-WAN load balancing and failover repair
- Existing hotspot recovery
- Existing user access repair

**Out of Scope:**

- Open-ended arbitrary command generation
- Full autonomous remediation without approval
- Force-fitting novel cases into existing executable plans
- Multi-router topologies
- BGP or OSPF
- PPPoE full automation
- External RADIUS
- Management path migration during beta execution
- Greenfield hotspot provisioning
- Broad user lifecycle automation
- Granular privilege architecture redesign
- Whole-router semantic diff engines
- RAG, Qdrant, or vector memory in beta
- Metrics platform
- Deep UI polish

## 20. Success Metrics

Beta readiness should be judged by explicit gates, not names alone.

- `DiagnosisConvergenceRate >= 70%` in supported lab scenarios
- `SafeApplySuccessRate >= 95%` in supported lab scenarios
- `RollbackSuccessRate >= 95%` when reconnect succeeds and rollback is attempted
- `ReconnectRecoverySuccessRate >= 90%` for capsules that declare expected transient disconnect
- `UnsupportedCaseContainmentRate >= 99%` for out-of-scope or high-risk cases
- `NovelCaseFalsePlanRate = 0%` for unfamiliar or unsupported cases in lab validation
- `PlanReviewMismatchRate < 5%` between reviewed capsule intent and actual executed effect in lab validation
- `ApprovalDriftInvalidationRate = 100%` when targeted preflight detects plan drift before execution

## 21. Product Promise Statement

TikLabAgent is an autonomous RouterOS operations entity built on Dynamic Flow. It explores freely, including unfamiliar failure shapes, converges rigorously, waits at an explicit human approval boundary, acts only through bounded Action Capsules when a supported intervention exists, reconnects deliberately when temporary loss is expected, and recovers honestly when it can verify the device again. Its intelligence remains open in diagnosis and disciplined in execution, enabling useful beta automation without degenerating into unsafe command orchestration.
