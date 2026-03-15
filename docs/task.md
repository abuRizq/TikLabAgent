
## 22. Beta Delivery Milestones and Task Breakdown

These milestones convert the operating model into implementation work. A milestone is complete only when its exit gate is satisfied. Later milestones must not absorb unfinished core safety or contract work from earlier milestones.

```mermaid
flowchart LR
M1["FoundationAndContracts"] --> M2["RouterGatewayAndIdentity"]
M2 --> M3["EvidenceAndDiagnosis"]
M3 --> M4["PlanningAndApproval"]
M4 --> M5["ExecutionReconnectRollback"]
M5 --> M6["ReviewSurfaceAndOperatorFlow"]
M5 --> M7["DualWanRepairPlaybook"]
M5 --> M8["HotspotRecoveryPlaybook"]
M5 --> M9["UserAccessRepairPlaybook"]
M6 --> M10["ValidationAndBetaReadiness"]
M7 --> M10
M8 --> M10
M9 --> M10
```

### Milestone 1 - Foundation and Contracts

**Objective:** Establish the Python project, typed domain contracts, persistence primitives, and development workflow that every later milestone depends on.

**Tasks:**

1. `M1.1` Create `pyproject.toml` with Python 3.13 minimum, package metadata, dependency groups, and standard commands for run, lint, type-check, and test.
2. `M1.2` Create the `src/tiklab_agent/` package layout defined in Section 6 and ensure imports align with those boundaries.
3. `M1.3` Add `src/tiklab_agent/config.py` with Pydantic settings for server, RouterOS transport, storage paths, approval expiry, reconnect defaults, and execution safety toggles.
4. `M1.4` Bootstrap `src/tiklab_agent/app.py` with a minimal FastAPI application and create a local CLI entry point under `src/tiklab_agent/cli/`.
5. `M1.5` Define shared Pydantic models and enums required everywhere: `ProblemInput`, `SessionContext`, `RiskLevel`, `ConnectivityImpact`, `TargetSelector`, `RouterIdentity`, `ApprovalState`, `ExecutionStatus`, and `RecoveryStatus`.
6. `M1.6` Define persistence models or repositories for sessions, approval tickets, run journals, audit events, and artifact references.
7. `M1.7` Create artifact storage conventions for exports, backups, targeted snapshots, review artifacts, and execution logs.
8. `M1.8` Add test scaffolding, async fixtures, fake gateways, and local tooling configuration for linting, formatting, and type-checking.

**Exit gate:**

- The FastAPI app boots.
- Settings load from environment without ad-hoc globals.
- Core domain models import cleanly and serialize deterministically.
- SQLite initialization works and base repository tests pass.

### Milestone 2 - Router Gateway and Identity

**Objective:** Build the async RouterOS access layer and the identity primitives that make reconnect-aware execution possible.

**Tasks:**

1. `M2.1` Implement `ScrapliRouterGateway` as the primary async SSH/CLI transport for command execution, exports, logs, telemetry, probes, and reconnect waiting.
2. `M2.2` Implement structured `RouterCommandSpec` and `RouterCommandResult` types so commands are rendered and recorded consistently.
3. `M2.3` Normalize RouterOS CLI prompt handling, command completion behavior, timeout behavior, and error extraction.
4. `M2.4` Implement gateway methods for `run`, `run_many`, `export_compact`, `fetch_logs`, `collect_telemetry`, `probe`, `fetch_identity`, and `wait_for_reconnect`.
5. `M2.5` Add connection retry policy, bounded backoff, and per-router mutual exclusion so two runs cannot mutate the same router concurrently.
6. `M2.6` Implement router identity capture and verification fields that remain stable across reconnects in supported lab scenarios.
7. `M2.7` Create a fake or recorded gateway for unit tests so flow, planning, and approval logic do not depend on a live router.

**Exit gate:**

- The gateway can connect to a lab router, run read-only commands, capture an export, fetch identity, and recover from a dropped session in a controlled test.
- Command failures are surfaced as structured results rather than raw transport exceptions only.

### Milestone 3 - Evidence and Diagnosis Core

**Objective:** Produce complete, typed, multi-source evidence and diagnosis results for supported beta domains without relying on logs alone.

**Tasks:**

1. `M3.1` Implement the `IntentAgent` so user language maps into typed intent candidates with bounded vocabulary and confidence.
2. `M3.2` Implement supported playbook matching across `DualWanRepairPlaybook`, `HotspotRecoveryPlaybook`, and `UserAccessRepairPlaybook`.
3. `M3.3` Build evidence collectors for interfaces, routes, route distance, mangle state, NAT state, hotspot state, user/group state, session counts, and management reachability.
4. `M3.4` Implement the probe runner for latency, packet loss, gateway reachability, and service readiness checks required by active playbooks.
5. `M3.5` Implement logs collection as corroborating evidence only and ensure logs cannot satisfy execution eligibility by themselves.
6. `M3.6` Define `EvidenceBundle`, `DiagnosisResult`, `AdvisoryResult`, and contradiction markers as typed models.
7. `M3.7` Implement the `HypothesisAgent` and deterministic ranking logic so probable causes, confidence, and evidence references are explicit.
8. `M3.8` Enforce the execution-eligibility inputs from Section 13: complete required evidence, no unresolved contradiction, confidence threshold, bounded risk, deterministic inverse steps, and declared post-checks.

**Exit gate:**

- Supported lab cases produce a typed diagnosis with evidence references and confidence.
- Unsupported or contradictory cases fall back to advisory.
- No diagnosis becomes `PlanReady` unless the eligibility inputs are complete.

### Milestone 4 - Planning, Capsules, and Approval Boundary

**Objective:** Turn a valid diagnosis into a precise, reviewable `ActionPlan` composed of bounded capsules and guarded by an approval boundary.

**Tasks:**

1. `M4.1` Implement the `ActionCapsule` contract exactly as defined in Section 11, including `target_selector`, `before_snapshots`, `inverse_steps`, `connectivity_impact`, and `max_disconnect_seconds`.
2. `M4.2` Implement the `ActionPlan` model, plan compiler, and plan hash generation.
3. `M4.3` Implement target-selector resolution and targeted snapshot capture for every executable capsule.
4. `M4.4` Build the `PlanReviewBuilder` so review artifacts show exact capsule operations, commands, inverse steps, reconnect expectations, risks, and targeted before-state.
5. `M4.5` Implement `PendingApproval` state, approval tickets, expiry handling, and binding to `plan_hash` and `router_fingerprint`.
6. `M4.6` Implement preflight drift detection by recapturing targeted snapshots and router identity immediately before the first mutation.
7. `M4.7` Invalidate approval when router identity or targeted state no longer matches the approved plan.
8. `M4.8` Ensure any material plan mutation forces full recompilation and a new approval cycle.

**Exit gate:**

- The system can produce a review artifact for a supported diagnosis without mutating the router.
- Approval is explicit, expiring, and invalidated on drift or fingerprint mismatch.

### Milestone 5 - Safe Execution, Reconnect, Rollback, and Audit

**Objective:** Execute approved plans stepwise, survive bounded transient disconnects, and recover only when router identity can be verified.

**Tasks:**

1. `M5.1` Implement `SafeExecutor` for capsule-by-capsule execution with precondition re-checks before apply.
2. `M5.2` Enforce connectivity-impact classes so only `none` and `expected_transient_disconnect` are executable in beta.
3. `M5.3` Implement `ReconnectController` with reconnect windows, `max_disconnect_seconds`, identity verification, and explicit transition to `ReconnectPending`.
4. `M5.4` Implement the `HealthCheckEngine` for connectivity, service, and playbook-specific post-checks after each critical step or batch.
5. `M5.5` Implement unexpected disconnect handling as critical failure and prevent further mutation until state is resolved.
6. `M5.6` Implement `RollbackOrchestrator` with reverse-order inverse steps, playbook-defined recovery capsules, and operator-approved same-device backup restore.
7. `M5.7` Persist run journals, command results, targeted snapshot results, reconnect outcomes, check results, and rollback markers into SQLite and filesystem artifacts.
8. `M5.8` Ensure the system escalates to operator intervention when reconnect times out or router identity cannot be verified.

**Exit gate:**

- A supported plan can execute successfully in lab conditions.
- A planned transient disconnect can pause execution and resume only after verified reconnect.
- Rollback can be attempted only after verified reconnect and is fully journaled.

### Milestone 6 - Review Surface and Operator Flow

**Objective:** Provide the minimum local product surface needed to inspect, approve, execute, and audit a plan safely.

**Tasks:**

1. `M6.1` Build a local FastAPI-served review surface that shows problem statement, diagnosis, evidence, active playbook, and plan status.
2. `M6.2` Display exact capsule operations, targeted snapshots, inverse steps, reconnect expectations, risk level, and approval expiry.
3. `M6.3` Add operator actions for approve, reject, apply, and view rollback outcome.
4. `M6.4` Add views for execution timeline, reconnect events, post-check results, and final advisory or recovery state.
5. `M6.5` Record operator identity or local actor metadata for every approval and manual action in the audit trail.
6. `M6.6` Expose clear UI states for drift invalidation, expired approval, reconnect timeout, unsupported case, and advisory-only outcome.

**Exit gate:**

- An operator can complete the supported beta flow end to end from review to execution result using the local UI.
- The review surface shows the same bounded intent that the executor actually applies.

### Milestone 7 - DualWanRepairPlaybook

**Objective:** Deliver the connectivity-continuity repair playbook for bounded dual-WAN balancing and failover issues.

**Tasks:**

1. `M7.1` Define the playbook manifest, intent matchers, evidence requirements, invariants, and escalation rules for dual-WAN repair.
2. `M7.2` Implement detectors for PCC misalignment, route distance problems, mangle inconsistency, NAT inconsistency, and asymmetric path drift.
3. `M7.3` Implement bounded capsules for route distance correction, mangle repair, and NAT consistency repair using explicit selectors and inverse steps.
4. `M7.4` Add targeted snapshots and post-checks for traffic continuity, gateway reachability, and failover readiness.
5. `M7.5` Classify every capsule's connectivity impact and keep any `management_path_change` scenario advisory-only.
6. `M7.6` Add advisory fallbacks for unsupported topologies or evidence gaps.
7. `M7.7` Build lab scenarios that cover supported repair paths and unsupported-case containment.

**Exit gate:**

- Supported dual-WAN repair cases pass continuity validation in the lab.
- Unsupported multi-router or management-path-changing cases are contained in advisory mode.

### Milestone 8 - HotspotRecoveryPlaybook

**Objective:** Deliver the access-service recovery playbook for repairing an existing hotspot safely.

**Tasks:**

1. `M8.1` Define the playbook manifest, intent matchers, evidence requirements, invariants, and escalation rules for hotspot recovery.
2. `M8.2` Implement evidence collection for hotspot interface or bridge binding, gateway settings, profile consistency, address pool references, and baseline service readiness.
3. `M8.3` Implement bounded capsules for repairing existing hotspot bindings, profile alignment, and baseline access policy consistency.
4. `M8.4` Add targeted snapshots and post-checks for hotspot service readiness and captive access recovery.
5. `M8.5` Enforce beta exclusions so greenfield provisioning and large topology reshaping remain advisory-only.
6. `M8.6` Add advisory fallbacks for unsupported hotspot layouts or evidence contradictions.
7. `M8.7` Build lab scenarios that validate successful repair and unsupported-case containment.

**Exit gate:**

- Supported hotspot break/fix cases can be diagnosed, reviewed, and repaired in lab conditions.
- Greenfield provisioning remains non-executable in beta.

### Milestone 9 - UserAccessRepairPlaybook

**Objective:** Deliver the administrative-control repair playbook without causing lockout or uncontrolled privilege changes.

**Tasks:**

1. `M9.1` Define the playbook manifest, intent matchers, evidence requirements, invariants, and escalation rules for existing user access repair.
2. `M9.2` Implement evidence collection for current users, groups, policy assignments, and currently viable operator access paths.
3. `M9.3` Implement lockout-risk checks that block plans which could remove the last verified management path.
4. `M9.4` Implement bounded capsules for repairing group assignments, restoring clearly required existing access, and revoking clearly incorrect access.
5. `M9.5` Add targeted snapshots and post-checks that confirm operator access remains valid after each change.
6. `M9.6` Enforce beta exclusions so broad lifecycle automation and privilege-architecture redesign remain advisory-only.
7. `M9.7` Build lab scenarios for safe repair, rejected risky plans, and advisory fallback.

**Exit gate:**

- Supported user access repair cases succeed without causing operator lockout in lab validation.
- Risky privilege changes are rejected before approval or forced into advisory mode.

### Milestone 10 - Validation, Hardening, and Beta Readiness

**Objective:** Prove that the implementation meets the beta promise through supported scenarios, failure drills, and explicit readiness gates.

**Tasks:**

1. `M10.1` Build a supported-scenario matrix for all three beta playbooks and a matching unsupported-case matrix for containment testing.
2. `M10.2` Add end-to-end lab tests for diagnosis, planning, approval, execution, reconnect handling, rollback, and advisory fallback.
3. `M10.3` Add drift invalidation tests to confirm approval is rejected when targeted preflight state changes before execution.
4. `M10.4` Add reconnect-window tests for capsules that declare `expected_transient_disconnect`.
5. `M10.5` Add rollback validation tests for cases where reconnect succeeds and rollback is attempted.
6. `M10.6` Measure and report the success metrics from Section 20 using execution logs and audit artifacts.
7. `M10.7` Verify that unsupported domains remain advisory-only and cannot silently enter execution.
8. `M10.8` Produce operator-facing beta runbooks covering approval flow, reconnect expectations, rollback limits, and intervention-required outcomes.

**Exit gate:**

- Supported lab scenarios meet the Section 20 thresholds.
- Unsupported or high-risk cases remain contained.
- Beta documentation and operator workflow are complete enough to run supervised trials.
