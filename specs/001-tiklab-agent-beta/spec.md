# Feature Specification: TikLabAgent Beta

**Feature Branch**: `001-tiklab-agent-beta`  
**Created**: 2026-03-15  
**Status**: Draft  
**Input**: Product Operating Model (`docs/OPERATING_MODEL.md`), Constitution (`.specify/memory/constitution.md`)

## User Scenarios & Testing *(mandatory)*

<!--
  User stories are ordered as independently deliverable slices.
  US1 alone is a viable MVP (diagnosis-only tool).
  US2 adds execution capability.
  US3–US5 add concrete playbooks that exercise US1+US2.
  US6 adds resilience for production-grade execution.
-->

### User Story 1 — Guided Diagnosis (Priority: P1)

An operator describes a RouterOS problem in natural language (e.g., "internet keeps dropping on WAN2," "hotspot users can't log in," "admin account locked out"). The system connects to the router over SSH, gathers multi-source evidence (config exports, telemetry, counters, probes, logs), generates competing hypotheses, eliminates weak ones, and presents a structured diagnosis with confidence scores, severity, evidence citations, and recommended next steps — even when no automated fix is available.

**Why this priority**: Everything else depends on the ability to connect, collect evidence, and reason about it. A diagnosis-only tool is already useful without execution capability.

**Independent Test**: Submit a problem description against a lab router with a known issue. Verify the system produces a structured diagnosis that correctly identifies the root cause, cites multi-source evidence, and outputs an advisory when no playbook matches.

**Acceptance Scenarios**:

1. **Given** a running RouterOS device reachable over SSH, **When** the operator submits "internet is unstable on WAN2," **Then** the system enters ExploreMode, collects interface status, route table, mangle rules, NAT rules, connection tracking, ping probes, and log entries, transitions to ConvergeMode, and returns a `DiagnosisResult` with ranked hypotheses each containing `confidence_score`, `severity`, and `evidence_refs`.
2. **Given** collected evidence contains contradictions (e.g., route present but gateway unreachable), **When** ConvergeMode detects the conflict, **Then** the system returns to ExploreMode to collect additional evidence before finalizing the diagnosis.
3. **Given** the diagnosed problem does not match any supported playbook, **When** convergence completes, **Then** the system produces an `AdvisoryResult` with probable causes, confidence scores, anomaly notes, and safe manual steps — without attempting to compile an ActionPlan.
4. **Given** a problem description that is vague or ambiguous, **When** the IntentNormalizer processes it, **Then** it produces typed `Intent` candidates with confidence, and the system requests clarification or proceeds with the strongest match depending on confidence threshold.

---

### User Story 2 — Reviewed Plan Execution (Priority: P2)

When diagnosis converges on a supported playbook with sufficient confidence, the system compiles an ActionPlan from bounded Action Capsules, presents it for human review (exact commands, inverse steps, connectivity impact, risks, approval expiry), waits for explicit approval, runs a preflight drift check, and executes stepwise with post-checks after each capsule.

**Why this priority**: Execution is the second layer of value. Without US1 there is nothing to execute; without US2, playbooks (US3–US5) cannot deliver automated fixes.

**Independent Test**: Inject a known-fixable issue on a lab router (e.g., wrong route distance). Verify the system diagnoses it, compiles a plan with correct capsules and inverses, blocks until approved, passes preflight, executes, and confirms success via post-checks.

**Acceptance Scenarios**:

1. **Given** a `DiagnosisResult` where a supported playbook matches with `confidence_score >= 0.80` and all evidence requirements are met, **When** the PlanCompiler runs, **Then** it produces an `ActionPlan` where every capsule has `id`, `summary`, `commands` (as `RouterCommandSpec`), `inverse_steps`, `post_checks`, `connectivity_impact`, and `risk_level`.
2. **Given** a compiled ActionPlan, **When** the system enters PendingApproval, **Then** the operator sees a review artifact showing exact capsule operations, inverse steps, reconnect expectations, risks, and a countdown expiry (default 10 min). No mutation occurs.
3. **Given** operator approval bound to `plan_hash` and `router_fingerprint`, **When** the system runs preflight drift check and targeted snapshots still match, **Then** ActMode begins and capsules execute stepwise with precondition re-checks and post-checks after each step.
4. **Given** operator approval, **When** preflight drift check detects that targeted snapshots no longer match, **Then** the approval is invalidated and the system returns to ConvergeMode.
5. **Given** the approval expiry window passes without action, **When** the operator later attempts to approve, **Then** the system rejects the stale approval and requires a new plan compilation cycle.
6. **Given** a capsule post-check fails during ActMode, **When** the failure is critical, **Then** execution stops immediately and the system enters RecoverMode.

---

### User Story 3 — Dual-WAN Continuity Repair (Priority: P3)

An operator reports unstable multi-WAN behavior (load balancing broken, failover not triggering, asymmetric paths). The system runs the `DualWanRepairPlaybook`: inspects PCC mangle rules, route distances, NAT masquerade rules, connection tracking, and gateway reachability, then diagnoses the specific failure and — if eligible — repairs it through targeted capsules (e.g., `AddMangleRule`, `UpdateRouteDistance`).

**Why this priority**: Connectivity Continuity is the highest-impact beta domain. Multi-WAN issues are immediately painful, bounded enough for safe automation, and common in the target user base.

**Independent Test**: Configure a lab router with a known PCC mismatch (e.g., missing mangle rule for one WAN). Submit "load balancing is broken." Verify the system diagnoses the exact mangle gap, proposes an `AddMangleRule` capsule with correct inverse, and after approval, applies and validates traffic continuity.

**Acceptance Scenarios**:

1. **Given** a dual-WAN router where one PCC mangle rule is missing, **When** the operator reports "load balancing broken," **Then** the system diagnoses the mangle gap with evidence from `/ip firewall mangle`, route table, and connection tracking, and compiles a plan with an `AddMangleRule` capsule.
2. **Given** a dual-WAN router where failover route distances are identical, **When** the operator reports "failover not working," **Then** the system diagnoses the distance conflict and proposes `UpdateRouteDistance` capsules with correct priorities.
3. **Given** a dual-WAN router where NAT masquerade is missing for one WAN interface, **When** diagnosed, **Then** the system detects the NAT inconsistency and either proposes a fix capsule or escalates to advisory if the fix is ambiguous.
4. **Given** a successful repair, **When** post-checks run, **Then** the system verifies traffic continuity via ping probes through each WAN path and confirms route/mangle state matches expectations.

---

### User Story 4 — Hotspot Service Recovery (Priority: P4)

An operator reports that an existing hotspot captive portal is broken (users cannot authenticate, splash page not loading, DHCP not assigning addresses). The system runs the `HotspotRecoveryPlaybook`: verifies interface/bridge bindings, DHCP server state, hotspot server profile, gateway consistency, and DNS redirect rules, then repairs the specific failure.

**Why this priority**: Hotspot issues are immediately visible to end users (customers can't get online), have bounded blast radius (single service), and repairs are well-defined and reversible.

**Independent Test**: Break a lab hotspot by unbinding its interface from the bridge. Submit "hotspot users can't connect." Verify the system diagnoses the binding issue, proposes repair, and after approval restores service.

**Acceptance Scenarios**:

1. **Given** a hotspot server where the interface is unbound from its bridge, **When** the operator reports "hotspot not working," **Then** the system diagnoses the missing bridge binding with evidence from `/interface bridge port`, `/ip hotspot`, and probe results, and proposes a repair capsule.
2. **Given** a hotspot profile with an incorrect `local-address` or mismatched `address-pool`, **When** diagnosed, **Then** the system proposes a `RepairHotspotProfile` capsule with the correct values derived from evidence.
3. **Given** a successful hotspot repair, **When** post-checks run, **Then** the system verifies DHCP lease assignment, splash page reachability, and DNS redirect functionality.

---

### User Story 5 — User Access Repair (Priority: P5)

An operator reports user access problems (admin locked out, user assigned to wrong group, conflicting privileges). The system runs the `UserAccessRepairPlaybook`: inspects user list, group memberships, active sessions, and privilege policies, then repairs mappings safely with lockout-risk checks.

**Why this priority**: Access issues are high-stakes but narrowly scoped in beta (existing user/group repair, not lifecycle automation). Safe to automate with lockout-risk guards.

**Independent Test**: Assign a lab user to an incorrect group. Submit "operator can't access firewall rules." Verify the system diagnoses the group mismatch, proposes `AssignExistingUserToGroup` with a lockout-risk check, and after approval corrects the mapping.

**Acceptance Scenarios**:

1. **Given** a user assigned to a group without the required policy, **When** the operator reports the access problem, **Then** the system diagnoses the group mismatch with evidence from `/user`, `/user group`, and active sessions, and proposes an `AssignExistingUserToGroup` capsule.
2. **Given** a proposed group change that would remove the last full-access admin, **When** the lockout-risk check runs, **Then** the system blocks the capsule and escalates to AdvisoryMode with a lockout warning.
3. **Given** a successful access repair, **When** post-checks run, **Then** the system verifies the user can authenticate and the expected policy now applies.

---

### User Story 6 — Resilient Execution with Reconnect and Rollback (Priority: P6)

When a capsule declares `expected_transient_disconnect`, the system enters ReconnectPending, waits for the SSH session to recover within the declared window, verifies router identity, and resumes execution. When post-checks fail, the system performs ordered rollback through inverse capsules. When reconnect times out, the system escalates to advisory.

**Why this priority**: Resilience is critical for production trust but not required for initial lab validation of the diagnosis and execution flow. Depends on US2 being stable first.

**Independent Test**: Execute a capsule that changes the management interface (simulated transient disconnect). Verify the system enters ReconnectPending, reconnects within the timeout, verifies identity, and resumes. Separately, inject a post-check failure and verify rollback executes inverse capsules in reverse order.

**Acceptance Scenarios**:

1. **Given** a capsule with `connectivity_impact = expected_transient_disconnect` and `max_disconnect_seconds = 30`, **When** SSH drops after apply, **Then** the system enters ReconnectPending, attempts reconnect until the timeout, and upon success verifies `RouterIdentity` matches the original fingerprint before resuming.
2. **Given** reconnect succeeds but post-checks fail after resumption, **When** the failure is detected, **Then** the system enters RecoverMode and applies inverse capsules in reverse execution order.
3. **Given** reconnect times out (SSH does not return within `max_disconnect_seconds`), **When** the timeout fires, **Then** the system enters AdvisoryMode with an operator intervention required message — no blind rollback is attempted.
4. **Given** reconnect succeeds but `RouterIdentity` does not match, **When** identity verification fails, **Then** the system enters AdvisoryMode and refuses to continue execution on an unverified device.
5. **Given** a rollback is executed, **When** all inverse capsules complete, **Then** the system runs the original post-checks in reverse to verify the router has returned to its pre-intervention state.

---

### Edge Cases

- What happens when the router is unreachable at session start? System must fail clearly before entering ExploreMode, not produce a partial diagnosis.
- What happens when evidence collection itself causes an error (e.g., command not supported on RouterOS version)? System must degrade gracefully, noting the missing evidence source and adjusting confidence accordingly.
- What happens when two playbooks both claim to support the intent? System must use evidence-based disambiguation, not arbitrary selection.
- What happens when the operator submits a problem outside all beta domains? System must produce a well-formed advisory, not an empty result or error.
- What happens when approval is granted but the router reboots between approval and preflight? Preflight drift check must catch the state change and invalidate the approval.
- What happens when a capsule inverse step itself fails during rollback? System must log the partial rollback state, stop further rollback, and escalate to advisory with exact recovery position.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST accept a natural-language problem description and produce a typed `Intent` via PydanticAI-backed IntentNormalizer.
- **FR-002**: System MUST connect to a single RouterOS device over async SSH using Scrapli and maintain session state throughout the flow.
- **FR-003**: System MUST collect evidence from at least config export, interface telemetry, route table, firewall/mangle/NAT state, and targeted ping probes before any diagnosis.
- **FR-004**: System MUST generate competing hypotheses, rank them by confidence/severity/evidence weight using a constrained PydanticAI HypothesisRanker, and eliminate weak candidates.
- **FR-005**: System MUST return to ExploreMode when ConvergeMode detects contradictory evidence, without losing previously collected data.
- **FR-006**: System MUST produce an `AdvisoryResult` with probable causes, confidence, and manual steps when no supported playbook matches or confidence is below threshold.
- **FR-007**: System MUST compile ActionPlans exclusively from registered Action Capsules with deterministic inverse steps — no free-form commands.
- **FR-008**: System MUST enforce human approval bound to `plan_hash`, `router_fingerprint`, and time-limited expiry before any mutation.
- **FR-009**: System MUST perform a preflight drift check (targeted snapshot comparison) between approval and the first mutating command.
- **FR-010**: System MUST execute capsules stepwise, re-checking preconditions before each apply, and running post-checks after each apply.
- **FR-011**: System MUST stop execution immediately on the first critical post-check failure.
- **FR-012**: System MUST capture an export baseline and create a same-device emergency backup before the first mutation.
- **FR-013**: System MUST persist a run journal (evidence, decisions, commands, results, rollback outcomes) in SQLite via AuditLedger.
- **FR-014**: System MUST classify capsule connectivity impact (`none`, `expected_transient_disconnect`, `management_path_change`, `unsafe_unknown`) before execution and refuse to execute `management_path_change` or `unsafe_unknown` capsules in beta.
- **FR-015**: System MUST enter ReconnectPending for capsules declaring `expected_transient_disconnect`, verify RouterIdentity after reconnect, and escalate to AdvisoryMode on timeout or identity mismatch.
- **FR-016**: System MUST perform ordered rollback (inverse capsules in reverse) when RecoverMode is triggered, and escalate to advisory if rollback itself fails.
- **FR-017**: System MUST serve a local review UI via FastAPI showing problem, evidence, diagnosis, plan details, approval controls, and execution results.
- **FR-018**: System MUST implement `DualWanRepairPlaybook` covering PCC alignment, failover route distance correction, mangle consistency, and NAT consistency.
- **FR-019**: System MUST implement `HotspotRecoveryPlaybook` covering interface/bridge binding, gateway/profile consistency, and service readiness validation.
- **FR-020**: System MUST implement `UserAccessRepairPlaybook` covering user/group mapping repair with lockout-risk checks.
- **FR-021**: System MUST use Pydantic v2 models for all domain contracts, session state, and structured outputs — no ad-hoc dictionaries.
- **FR-022**: System MUST use structured `RouterCommandSpec` objects for all command emission — no raw command strings in capsule definitions.

### Key Entities

- **ProblemInput**: Entry point for a new session — problem description text, optional router host/port, and operator identifier.
- **SessionContext**: Holds session state across the full flow — problem description, router connection, evidence bundle, hypothesis set, proposed plan, approval ticket, router fingerprint, reconnect contract, and execution log. Pydantic v2 model family.
- **Intent**: Type alias for `IntentCandidate`. Typed operational intent derived from user input (e.g., `internet_unstable`, `hotspot_broken`, `access_misconfigured`). Produced by IntentNormalizer. Used by `Playbook.supports()` and `PlaybookRegistry.match()`.
- **EvidenceBundle**: Aggregated multi-source evidence — config sections, telemetry records, probe results, log entries. Each item tagged with source, timestamp, and collection method.
- **Hypothesis**: A ranked probable cause with `confidence_score`, `severity`, `evidence_refs`, and `elimination_reason` (if eliminated).
- **DiagnosisResult**: Output of ConvergeMode — ranked hypotheses, leading cause, confidence, whether `PlanReady` or `AdvisoryOnly`.
- **ConvergeResult**: Return value of `DynamicFlowEngine.converge()` — final flow outcome, next phase, whether contradictions were found, matched playbook, and confidence.
- **LogEntry**: Timestamped log message collected from the router via `RouterGateway.fetch_logs()`.
- **ActionPlan**: Ordered sequence of Action Capsules compiled from diagnosis, with `plan_hash` (computed), `target_router_fingerprint`, and `expires_at`. The plan carries the fingerprint and expiry so that the approval can be validated against them; `ApprovalTicket` mirrors these fields as a binding record.
- **ActionCapsule**: Bounded operation unit — `id`, `summary`, `target_selector`, `preconditions`, `before_snapshots`, `commands` (`RouterCommandSpec`), `post_checks`, `inverse_steps`, `connectivity_impact`, `max_disconnect_seconds`, `risk_level`.
- **RollbackPlan**: Inverse capsules in reverse execution order plus any playbook-specific recovery capsules. Produced by `Playbook.rollback_plan()`.
- **RouterCommandSpec**: Transport-agnostic command descriptor — command text, expected output pattern, timeout, error patterns.
- **RouterIdentity**: Router fingerprint for identity verification — system identity, serial number, board name, RouterOS version.
- **ApprovalTicket**: Binds approval to `plan_hash`, `router_fingerprint`, `approved_at`, `expires_at`, and `approver`. Fields `plan_hash` and `router_fingerprint` must match the `ActionPlan` at preflight time.
- **AuditEntry**: Immutable ledger record — timestamp, phase, action, inputs, outputs, outcome.
- **PlaybookManifest**: Playbook metadata — id, name, domain, supported intents, risk class, confidence threshold, evidence policy.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `DiagnosisConvergenceRate >= 70%` — system correctly identifies the root cause in at least 70% of supported lab scenarios.
- **SC-002**: `SafeApplySuccessRate >= 95%` — approved plans execute to completion without triggering rollback in at least 95% of supported lab scenarios.
- **SC-003**: `RollbackSuccessRate >= 95%` — when rollback is triggered and a verified session exists, inverse capsules restore pre-intervention state in at least 95% of cases.
- **SC-004**: `ReconnectRecoverySuccessRate >= 90%` — for capsules declaring expected transient disconnect, the system successfully reconnects and resumes in at least 90% of cases.
- **SC-005**: `UnsupportedCaseContainmentRate >= 99%` — out-of-scope or high-risk cases produce advisory output without attempting execution in at least 99% of cases.
- **SC-006**: `NovelCaseFalsePlanRate = 0%` — unfamiliar or unsupported cases never produce a compiled ActionPlan in lab validation.
- **SC-007**: `PlanReviewMismatchRate < 5%` — the reviewed capsule intent matches the actual executed effect in at least 95% of lab validations.
- **SC-008**: `ApprovalDriftInvalidationRate = 100%` — preflight drift detection invalidates approval in 100% of cases where targeted state has changed between approval and execution.
