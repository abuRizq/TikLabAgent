# Tasks: TikLabAgent Beta

**Input**: Design documents from `specs/001-tiklab-agent-beta/`  
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Organization**: Tasks grouped by user story. US1 alone delivers a viable MVP. US3–US5 and US6 can all proceed in parallel after US2.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: US1, US2, US3, US4, US5, US6
- Exact file paths from plan.md project structure

---

## Phase 1: Setup

**Purpose**: Project scaffolding, dependency management, tooling

- [x] T001 Create directory structure per plan.md — all `__init__.py` files under `src/tiklab_agent/` and subpackages (`domain/`, `flow/`, `reasoning/`, `routeros/`, `evidence/`, `playbooks/`, `actions/`, `planning/`, `approval/`, `execution/`, `health/`, `rollback/`, `review/`, `store/`, `audit/`, `cli/`), plus `tests/mocks/` with `__init__.py` for mock gateway and test playbook
- [x] T002 Create `pyproject.toml` with project metadata, Python 3.13+ requirement, and dependencies: `fastapi[standard]`, `pydantic>=2.9`, `pydantic-settings`, `pydantic-ai`, `scrapli[asyncssh]`, `scrapli-community`, `aiosqlite`, `jinja2`; dev dependencies: `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`
- [x] T003 [P] Create `tests/conftest.py` with shared fixtures placeholder and `tests/unit/`, `tests/integration/`, `tests/contract/` directories with `__init__.py`
- [x] T004 [P] Create `ruff.toml` with linting and formatting configuration (line-length 99, target Python 3.13)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core domain models, configuration, storage, gateway protocol, playbook protocol, testing infrastructure, and application skeleton that ALL user stories depend on

**CRITICAL**: No user story work can begin until this phase is complete

- [x] T005 [P] Implement enums in `src/tiklab_agent/domain/enums.py` — `FlowPhase`, `ConnectivityImpact`, `RiskLevel`, `DiagnosisOutcome`, `ApprovalState`, `ExecutionOutcome`, `ReconnectOutcome`, `RecoveryOutcome`, `EvidenceSource` per data-model.md §1
- [x] T006 [P] Implement command models in `src/tiklab_agent/domain/commands.py` — `RouterCommandSpec`, `RouterCommandResult` per data-model.md §2
- [x] T007 [P] Implement identity model in `src/tiklab_agent/domain/identity.py` — `RouterIdentity` with SHA-256 `fingerprint` computed field per data-model.md §2
- [x] T008 Implement all domain models in `src/tiklab_agent/domain/models.py` — `ProblemInput`, `ConvergeResult`, `LogEntry`, `EvidenceItem`, `EvidenceBundle`, `Intent` (type alias for `IntentCandidate`), `IntentCandidate`, `IntentResult`, `Hypothesis`, `DiagnosisResult`, `TelemetrySpec`, `TelemetryRecord`, `ProbeSpec`, `ProbeResult`, `TargetSelector`, `Condition`, `SnapshotSpec`, `HealthCheck`, `CapsuleDefinition`, `ActionPlan` (with `plan_hash` computed field, `target_router_fingerprint`, `expires_at`), `PreflightResult`, `RollbackPlan`, `ApprovalTicket` (with `is_expired` property), `CapsuleExecutionRecord`, `ExecutionResult`, `ReconnectResult`, `RecoveryResult`, `PlaybookManifest`, `SessionContext`, `AuditEntry`, `AdvisoryResult` per data-model.md §3–§16. Validate all models compile and cross-reference correctly before proceeding. (depends on T005, T006, T007)
- [x] T009 [P] Implement configuration in `src/tiklab_agent/config.py` — `RouterConnection` model, `AgentSettings` via `pydantic-settings` with `TIKLAB_` env prefix per data-model.md §17
- [x] T010 Implement SQLite store in `src/tiklab_agent/store/sqlite.py` — async connection management via aiosqlite, startup schema creation (`audit_entries`, `sessions`, `artifacts` tables with indexes) per data-model.md §18 (depends on T008)
- [x] T011 [P] Implement artifact storage in `src/tiklab_agent/store/artifacts.py` — filesystem-based storage for export baselines, backups, snapshots, evidence files with session-scoped directories
- [x] T012 Implement AuditLedger in `src/tiklab_agent/audit/ledger.py` — append-only `AuditEntry` recording, query by session_id, query by phase. Tasks that integrate `ledger.record()` call-sites: T031 (flow engine transitions), T041 (executor steps), T064 (rollback events). (depends on T008, T010)
- [x] T013 Implement session persistence in `src/tiklab_agent/store/sessions.py` — save/load `SessionContext` to/from the `sessions` SQLite table, query by session_id, list active sessions. This bridges the flow engine (in-memory session) with the review UI (HTTP-based session access for asynchronous approval). (depends on T008, T010)
- [x] T014 Implement RouterGateway protocol in `src/tiklab_agent/routeros/gateway.py` — `RouterGateway` Protocol class with all methods from contracts/router-gateway.md, typed exception classes (`RouterConnectionError`, `RouterCommandError`, `RouterTimeoutError`) (depends on T006, T007, T008)
- [x] T015 Implement ScrapliRouterGateway in `src/tiklab_agent/routeros/scrapli_gateway.py` — async Scrapli transport using `mikrotik_routeros` platform, `connect()`, `disconnect()`, `is_connected()`, `run()`, `run_many()`, `export_compact()`, `fetch_logs()`, `collect_telemetry()`, `probe()`, `fetch_identity()`, `wait_for_reconnect()`, `create_backup()` (depends on T014)
- [x] T016 Implement ActionCapsule base in `src/tiklab_agent/actions/capsule.py` — `ActionCapsule` Protocol from contracts/action-capsule.md, `BaseCapsule` abstract class with comment-tag generation (`tiklab:<session_id>:<capsule_id>`), and **initial** `CapsuleDefinition` model validator (enforce `max_disconnect_seconds` when impact is `EXPECTED_TRANSIENT_DISCONNECT`). T016 owns the first implementation; T071 performs a later review/audit pass. (depends on T008)
- [x] T017 Implement Playbook Protocol in `src/tiklab_agent/playbooks/protocol.py` — `Playbook` Protocol class with all methods from contracts/playbook.md: `manifest`, `supports()`, `collect_evidence()`, `diagnose()`, `build_plan()`, `validate_plan()`, `preflight()`, `health_checks()`, `rollback_plan()`. Return types include `RollbackPlan`, `HealthCheck`, `PlaybookManifest`, etc. (depends on T008)
- [x] T018 Implement PlaybookRegistry in `src/tiklab_agent/playbooks/registry.py` — `register()`, `match()` by intent (returns ordered list for disambiguation), `get()` by id, `all()` per contracts/playbook.md (depends on T008, T017)
- [x] T019 Implement mock RouterGateway in `tests/mocks/gateway.py` — `FakeRouterGateway` implementing the `RouterGateway` Protocol with canned responses, configurable error injection, and deterministic outputs. Register as a pytest fixture in `tests/conftest.py`. Required for all integration tests (US1–US6) to run without a live router. (depends on T014)
- [x] T020 Implement FastAPI app factory in `src/tiklab_agent/app.py` — create app, mount static/templates, startup hook for SQLite schema, inject `AgentSettings` as dependency (depends on T009, T010)
- [x] T021 Create Jinja2 base template in `src/tiklab_agent/review/templates/base.html` — minimal responsive layout, CSS (no framework, server-rendered per operating model §18) (depends on T020)
- [x] T022 Implement synthetic test capsule and test playbook in `tests/mocks/test_playbook.py` — minimal `TestCapsule` (identity apply/inverse) and `TestPlaybook` (implements `Playbook` Protocol with trivial logic) for validating the US2 plan/execute pipeline before real playbooks are available. Register as a pytest fixture in `tests/conftest.py`. (depends on T016, T017)

**Checkpoint**: Foundation ready — domain models validated (including `ProblemInput`, `ConvergeResult`, `LogEntry`, `RollbackPlan`), gateway and playbook protocols defined, mock gateway and test playbook available for testing, session persistence wired, store operational, app serves

---

## Phase 3: User Story 1 — Guided Diagnosis (Priority: P1) MVP

**Goal**: Operator describes a problem → system connects, collects multi-source evidence, generates hypotheses, returns structured diagnosis or advisory

**Independent Test**: Submit a problem description against a lab router (or mock gateway). Verify structured diagnosis with ranked hypotheses, confidence scores, and evidence citations. Verify advisory output when no playbook matches.

### Implementation for User Story 1

- [x] T023 [P] [US1] Implement IntentAgent in `src/tiklab_agent/reasoning/intent_agent.py` — PydanticAI `Agent[SessionContext, IntentResult]` with system prompt constraining to RouterOS operational intents, typed `IntentResult` output, confidence-based selection or clarification request (depends on T008)
- [x] T024 [P] [US1] Implement EvidenceCollector in `src/tiklab_agent/evidence/collector.py` — orchestrates TelemetryCollector and ProbeRunner, wraps results in `EvidenceBundle`, records missing sources, handles per-command errors gracefully (depends on T008, T014)
- [x] T025 [P] [US1] Implement TelemetryCollector in `src/tiklab_agent/evidence/telemetry.py` — parallel `RouterCommandSpec` dispatch for interface status, route table, mangle rules, NAT rules, connection tracking summary, queue stats; returns `TelemetryRecord` list (depends on T006, T008, T014)
- [x] T026 [P] [US1] Implement ProbeRunner in `src/tiklab_agent/evidence/probes.py` — ping, traceroute, DNS, TCP connect probes via RouterOS CLI (`/tool ping`, `/tool traceroute`); returns `ProbeResult` (depends on T006, T008, T014)
- [x] T027 [US1] Implement HypothesisAgent in `src/tiklab_agent/reasoning/hypothesis_agent.py` — PydanticAI `Agent` that ranks provided `Hypothesis` list against `EvidenceBundle`, assigns `confidence_score`/`severity`/`evidence_refs`, eliminates weak candidates; constrained to rank only, never generate actions (depends on T008, T024)
- [x] T028 [US1] Implement AdvisoryAgent in `src/tiklab_agent/reasoning/advisory_agent.py` — PydanticAI `Agent` that generates `AdvisoryResult` with probable causes, anomaly notes, evidence summary, and safe manual steps from diagnosis context (depends on T008)
- [x] T029 [US1] Implement flow states for US1 in `src/tiklab_agent/flow/states.py` — `ExploreState` (dispatches to EvidenceCollector), `ConvergeState` (dispatches to HypothesisAgent, evaluates contradictions, determines `PLAN_READY` vs `ADVISORY_ONLY`; includes multi-playbook disambiguation when `PlaybookRegistry.match()` returns multiple candidates — use evidence-based confidence comparison to select the best match), `AdvisoryState` (dispatches to AdvisoryAgent) (depends on T018, T023, T024, T027, T028)
- [x] T030 [US1] Implement flow transitions for US1 in `src/tiklab_agent/flow/transitions.py` — `EXPLORE → CONVERGE` (sufficient evidence), `CONVERGE → EXPLORE` (contradictions detected, under max iterations), `CONVERGE → ADVISORY` (no playbook match or low confidence), `InvalidTransitionError` for illegal transitions (depends on T005)
- [x] T031 [US1] Implement DynamicFlowEngine in `src/tiklab_agent/flow/engine.py` — `start_session(input: ProblemInput)` (connect, capture identity, create SessionContext; handle router-unreachable at session start with explicit error and graceful fallback to advisory mode), `explore()` (delegate to ExploreState), `converge()` (delegate to ConvergeState, check contradictions) returning `ConvergeResult`; integrate `AuditLedger.record()` at each phase transition; persist session via `SessionStore` after each state change. US1 scope: explore + converge + advisory only (depends on T012, T013, T015, T029, T030)
- [x] T032 [US1] Implement review routes for diagnosis in `src/tiklab_agent/review/router.py` — FastAPI routes: `POST /sessions` (start session via `ProblemInput`), `GET /sessions/{id}` (session status from `SessionStore`), `GET /sessions/{id}/diagnosis` (diagnosis result or advisory) (depends on T013, T020, T031)
- [x] T033 [US1] Create session template in `src/tiklab_agent/review/templates/session.html` — show problem description, current phase, evidence collection progress (depends on T021)
- [x] T034 [US1] Create diagnosis template in `src/tiklab_agent/review/templates/diagnosis.html` — show ranked hypotheses with confidence bars, evidence citations, advisory notes and manual steps when advisory (depends on T021)
- [x] T035 [US1] Implement CLI entry point in `src/tiklab_agent/cli/main.py` — `serve` command (start uvicorn), `diagnose` command (create session, run explore+converge, print result) (depends on T020, T031)

**Checkpoint**: US1 complete — diagnosis-only MVP functional. Operator can submit a problem, system connects to router, collects evidence, and returns structured diagnosis or advisory via CLI and review UI. Session state persisted for async review.

---

## Phase 4: User Story 2 — Reviewed Plan Execution (Priority: P2)

**Goal**: When diagnosis produces PlanReady, compile ActionPlan from capsules, present for review with approval gate, execute stepwise with post-checks

**Independent Test**: Use the synthetic test capsule/playbook (T022) to validate the pipeline. Inject a known-fixable issue. Verify plan compilation with correct capsules/inverses, approval gate, preflight drift check, stepwise execution, post-check verification.

### Implementation for User Story 2

- [x] T036 [P] [US2] Implement ConstraintField in `src/tiklab_agent/planning/constraint.py` — evaluate execution eligibility: playbook matched without force-fit, evidence complete, no contradictions, `confidence >= threshold`, plan risk within limit, all capsules have inverses and post-checks, connectivity impact is executable in beta (depends on T008)
- [x] T037 [P] [US2] Implement PlanCompiler in `src/tiklab_agent/planning/compiler.py` — take `DiagnosisResult` + matched `Playbook`, call `playbook.build_plan()`, validate all capsules (inverses, post-checks, impact class), compute `plan_hash`, set `target_router_fingerprint` and `expires_at`, reject `MANAGEMENT_PATH_CHANGE` and `UNSAFE_UNKNOWN` capsules (depends on T008, T016, T018)
- [x] T038 [P] [US2] Implement PlanReviewBuilder in `src/tiklab_agent/planning/review.py` — generate operator-facing review artifact: capsule summaries, exact commands, inverse steps, connectivity impact, risk assessment, approval expiry countdown (depends on T008)
- [x] T039 [US2] Implement ApprovalController in `src/tiklab_agent/approval/controller.py` — create `ApprovalTicket` bound to `plan_hash` + `router_fingerprint` + expiry (mirrored from `ActionPlan`), approve (verify not expired, bind approval timestamp), reject (record reason), invalidate (on drift), check expiry (depends on T008)
- [x] T040 [US2] Implement preflight drift checker in `src/tiklab_agent/execution/preflight.py` — re-capture targeted snapshots for every capsule, compare against plan-time snapshots, re-verify `RouterIdentity` fingerprint matches `ActionPlan.target_router_fingerprint`, return `PreflightResult` with mismatch details (depends on T008, T014)
- [x] T041 [US2] Implement SafeExecutor in `src/tiklab_agent/execution/executor.py` — capture export baseline and backup before first mutation, execute capsules stepwise (re-check preconditions → capture before-snapshots → run commands → run post-checks → record result), stop on first critical failure, emit `CapsuleExecutionRecord` per capsule, integrate `AuditLedger.record()` at each execution step (depends on T008, T012, T014, T016, T040)
- [x] T042 [US2] Implement HealthCheckEngine in `src/tiklab_agent/health/checks.py` — run `HealthCheck` list against gateway, match `success_pattern`/`failure_pattern`, return pass/fail per check with raw output (depends on T006, T008, T014)
- [x] T043 [US2] Extend flow states in `src/tiklab_agent/flow/states.py` — add `PendingApprovalState` (present plan, wait for approval), `ActState` (run preflight, delegate to SafeExecutor); update `ConvergeState` to call PlanCompiler when `PLAN_READY` (depends on T029, T036, T037, T039, T041)
- [x] T044 [US2] Extend flow transitions in `src/tiklab_agent/flow/transitions.py` — add `CONVERGE → PENDING_APPROVAL` (plan ready), `PENDING_APPROVAL → ACT` (approved + preflight clean), `PENDING_APPROVAL → CONVERGE` (expired or drift), `PENDING_APPROVAL → terminal` (rejected), `ACT → terminal` (success) (depends on T030)
- [x] T045 [US2] Extend DynamicFlowEngine in `src/tiklab_agent/flow/engine.py` — add `await_approval()` and `execute()` methods per contracts/flow-engine.md; persist session state after plan compilation and approval events (depends on T031, T043, T044)
- [x] T046 [US2] Implement plan review routes in `src/tiklab_agent/review/router.py` — `GET /sessions/{id}/plan` (plan review artifact), `POST /sessions/{id}/approve` (approve via `SessionStore` lookup), `POST /sessions/{id}/reject` (reject), `GET /sessions/{id}/execution` (execution status/result) (depends on T013, T032, T039, T045)
- [x] T047 [US2] Create plan review template in `src/tiklab_agent/review/templates/plan_review.html` — capsule table (summary, commands, inverse, impact, risk), approval button with expiry countdown, reject button (depends on T021)
- [x] T048 [US2] Create execution template in `src/tiklab_agent/review/templates/execution.html` — stepwise progress, per-capsule outcome, post-check results, final outcome (depends on T021)
- [x] T049 [US2] Extend CLI in `src/tiklab_agent/cli/main.py` — `diagnose` command now continues through plan compilation and approval prompt when `PLAN_READY`; add `approve` and `reject` subcommands (depends on T035, T045)

**Checkpoint**: US2 complete — full diagnosis → plan → approval → execution pipeline functional. Plans compile from capsules, approval gate enforced, preflight drift check runs, execution proceeds stepwise. Validated with synthetic test playbook (T022).

---

## Phase 5: User Story 3 — Dual-WAN Continuity Repair (Priority: P3)

**Goal**: Diagnose and repair multi-WAN issues (PCC mismatch, failover distance, NAT gaps) via DualWanRepairPlaybook

**Independent Test**: Lab router with known PCC mangle gap. Submit "load balancing broken." Verify diagnosis, plan with `AddMangleRule` capsule, execution, and traffic continuity post-checks.

### Implementation for User Story 3

- [x] T050 [P] [US3] Implement `AddMangleRule` capsule in `src/tiklab_agent/actions/mangle.py` — parameterized by chain, action, matcher, comment; generates `RouterCommandSpec` for `/ip firewall mangle add`; inverse removes by comment tag; connectivity impact `none`; risk `low` (depends on T016)
- [x] T051 [US3] Implement `RemoveMangleRule` capsule in `src/tiklab_agent/actions/mangle.py` — targets rule by comment; inverse re-adds with captured parameters from before-snapshot; connectivity impact `none`; risk `medium`. Same file as T050; must follow T050. (depends on T016, T050)
- [x] T052 [P] [US3] Implement `UpdateRouteDistance` capsule in `src/tiklab_agent/actions/route.py` — parameterized by route selector, gateway, new distance; inverse restores original distance from snapshot; connectivity impact `none`; risk `low` (depends on T016)
- [x] T053 [P] [US3] Implement `AddNatMasquerade` capsule in `src/tiklab_agent/actions/firewall.py` — parameterized by out-interface, comment; inverse removes by comment tag; also implement `InsertFirewallRule` for general firewall rule insertion; connectivity impact `none`; risk `low` (depends on T016)
- [x] T054 [US3] Implement DualWanRepairPlaybook in `src/tiklab_agent/playbooks/dual_wan.py` — `PlaybookManifest` (id `dual_wan_repair`, domain `connectivity_continuity`, intents `internet_unstable`/`load_balancing_broken`/`failover_not_working`/`wan_asymmetric`), `supports()`, `collect_evidence()` (mangle print detail, route table, NAT rules, connection tracking, gateway pings per WAN), `diagnose()` (PCC alignment analysis, route distance conflict detection, NAT consistency check, asymmetric path detection), `build_plan()` (select capsules from T050–T053), `validate_plan()`, `preflight()`, `health_checks()` (ping through each WAN, verify mangle/route/NAT state), `rollback_plan()` (return `RollbackPlan` with inverse capsules). Consider splitting `diagnose()` RouterOS-specific analysis from boilerplate Playbook methods if complexity warrants it. (depends on T018, T050, T051, T052, T053)
- [x] T055 [US3] Register DualWanRepairPlaybook in `src/tiklab_agent/playbooks/__init__.py` — auto-register on import so PlaybookRegistry includes it at startup (depends on T018, T054)

**Checkpoint**: US3 complete — dual-WAN diagnosis and repair works end-to-end. PCC, failover, NAT issues diagnosed and repaired with bounded capsules.

---

## Phase 6: User Story 4 — Hotspot Service Recovery (Priority: P4)

**Goal**: Diagnose and repair broken hotspot captive portals via HotspotRecoveryPlaybook

**Independent Test**: Lab router with hotspot interface unbound from bridge. Submit "hotspot not working." Verify diagnosis, repair capsule, service restoration post-checks.

### Implementation for User Story 4

- [ ] T056 [P] [US4] Implement `RepairHotspotProfile` capsule in `src/tiklab_agent/actions/hotspot_caps.py` — parameterized by profile name, local-address, address-pool, dns-name; inverse restores original values from snapshot; connectivity impact `none`; risk `medium` (depends on T016)
- [ ] T057 [US4] Implement `RepairBridgeBinding` capsule in `src/tiklab_agent/actions/hotspot_caps.py` — parameterized by bridge name, interface name; inverse removes bridge port by comment tag; connectivity impact `expected_transient_disconnect` with `max_disconnect_seconds=15`; risk `medium`. Same file as T056; must follow T056. (depends on T016, T056)
- [ ] T058 [US4] Implement HotspotRecoveryPlaybook in `src/tiklab_agent/playbooks/hotspot.py` — `PlaybookManifest` (id `hotspot_recovery`, domain `access_service_recovery`, intents `hotspot_broken`/`captive_portal_down`/`hotspot_auth_failing`/`hotspot_dhcp_failing`), `collect_evidence()` (bridge port list, hotspot server/profile print, DHCP server status, IP address list, DNS settings), `diagnose()` (binding verification, profile consistency, gateway/pool alignment, DHCP state), `build_plan()`, `health_checks()` (DHCP lease test, splash page reachability probe, DNS redirect check), `rollback_plan()` (return `RollbackPlan`) (depends on T018, T056, T057)
- [ ] T059 [US4] Register HotspotRecoveryPlaybook in `src/tiklab_agent/playbooks/__init__.py` (depends on T018, T058)

**Checkpoint**: US4 complete — hotspot recovery works end-to-end. Binding, profile, and gateway issues diagnosed and repaired.

---

## Phase 7: User Story 5 — User Access Repair (Priority: P5)

**Goal**: Diagnose and repair user/group mapping issues via UserAccessRepairPlaybook with lockout-risk guards

**Independent Test**: Lab user in wrong group. Submit "operator can't access firewall rules." Verify diagnosis, `AssignExistingUserToGroup` capsule with lockout check, repair, post-check.

### Implementation for User Story 5

- [ ] T060 [P] [US5] Implement `AssignExistingUserToGroup` capsule in `src/tiklab_agent/actions/user_caps.py` — parameterized by username, target group; inverse restores original group from snapshot; connectivity impact `none`; risk `medium`; includes lockout-risk precondition (check that at least one other full-access admin remains) (depends on T016)
- [ ] T061 [US5] Implement UserAccessRepairPlaybook in `src/tiklab_agent/playbooks/user_access.py` — `PlaybookManifest` (id `user_access_repair`, domain `administrative_control_safety`, intents `access_denied`/`user_locked_out`/`wrong_permissions`/`group_mismatch`), `collect_evidence()` (user list, group list, group policies, active sessions), `diagnose()` (group mismatch detection, privilege conflict detection, lockout risk analysis), `build_plan()` (select capsule from T060, block if lockout risk), `health_checks()` (verify user can authenticate, verify policy applies), `rollback_plan()` (return `RollbackPlan`) (depends on T018, T060)
- [ ] T062 [US5] Register UserAccessRepairPlaybook in `src/tiklab_agent/playbooks/__init__.py` (depends on T018, T061)

**Checkpoint**: US5 complete — user access repair works end-to-end. Group mismatch fixed safely with lockout-risk guards.

---

## Phase 8: User Story 6 — Resilient Execution with Reconnect and Rollback (Priority: P6)

**Goal**: Handle expected transient disconnects with identity-verified reconnect, and perform ordered rollback when post-checks fail

**Independent Test**: Execute capsule with `expected_transient_disconnect`. Verify ReconnectPending → identity verification → resume. Inject post-check failure, verify inverse capsules in reverse order.

**Note**: US6 depends only on US2 (execution infrastructure), not on US3–US5. It can proceed in parallel with Phases 5–7.

### Implementation for User Story 6

- [ ] T063 [US6] Implement ReconnectController in `src/tiklab_agent/rollback/reconnect.py` — `wait_for_reconnect()` using gateway retry loop, `verify_identity()` comparing fingerprints, return `ReconnectResult` with outcome, escalate to `ADVISORY` on timeout or identity mismatch (depends on T008, T014)
- [ ] T064 [US6] Implement RollbackOrchestrator in `src/tiklab_agent/rollback/orchestrator.py` — accept `ExecutionResult` with capsule records, compute inverse sequence (reverse order of executed capsules) as `RollbackPlan`, execute inverse commands via gateway, run verification checks after each inverse, stop and escalate on inverse failure, return `RecoveryResult`, integrate `AuditLedger.record()` at each rollback event (depends on T008, T012, T014, T016, T042)
- [ ] T065 [US6] Extend flow states in `src/tiklab_agent/flow/states.py` — add `ReconnectPendingState` (delegate to ReconnectController, transition based on outcome), `RecoverState` (delegate to RollbackOrchestrator, transition based on outcome) (depends on T029, T063, T064)
- [ ] T066 [US6] Extend flow transitions in `src/tiklab_agent/flow/transitions.py` — add `ACT → RECONNECT_PENDING` (expected transient disconnect), `ACT → RECOVER` (post-check failed), `RECONNECT_PENDING → ACT` (reconnected + verified), `RECONNECT_PENDING → RECOVER` (reconnected + validation failed), `RECONNECT_PENDING → ADVISORY` (timeout or identity mismatch), `RECOVER → terminal` (recovered), `RECOVER → ADVISORY` (partial recovery) (depends on T030)
- [ ] T067 [US6] Extend DynamicFlowEngine in `src/tiklab_agent/flow/engine.py` — add `reconnect()` and `recover()` methods; update `execute()` to detect `EXPECTED_TRANSIENT_DISCONNECT` capsules and transition to ReconnectPending on SSH drop (depends on T031, T065, T066)
- [ ] T068 [US6] Extend SafeExecutor in `src/tiklab_agent/execution/executor.py` — detect capsule `connectivity_impact`, on SSH drop after apply check if impact is `EXPECTED_TRANSIENT_DISCONNECT` → return `DISCONNECT` outcome (not `CRITICAL_FAILURE`); otherwise treat as critical failure (depends on T041)

**Checkpoint**: US6 complete — full resilience loop operational. Reconnect with identity verification, ordered rollback, partial recovery escalation.

---

## Phase 9: Polish and Cross-Cutting Concerns

**Purpose**: Final integration, error handling hardening, review UI completion

- [ ] T069 [P] Add structured logging throughout `src/tiklab_agent/` — use Python `logging` with JSON formatter, log phase transitions, evidence collection, hypothesis ranking, plan compilation, approval events, execution steps, rollback events
- [ ] T070 [P] Harden error handling in `src/tiklab_agent/routeros/scrapli_gateway.py` — graceful degradation on command errors (unsupported commands, parse failures), connection retry with backoff, clean session teardown on unexpected errors
- [ ] T071 [P] Add domain model validators in `src/tiklab_agent/domain/models.py` — comprehensive review and audit pass for all validators: verify/extend `CapsuleDefinition` (T016 implements initial; T071 audits), add `ActionPlan` validator (reject capsules with `MANAGEMENT_PATH_CHANGE` or `UNSAFE_UNKNOWN`, verify `target_router_fingerprint` is set), add `ApprovalTicket` validator (expiry must be future)
- [ ] T072 Review UI integration pass — verify all templates render correctly with real data from each user story flow, add error state templates, add navigation between session → diagnosis → plan → execution views
- [ ] T073 Run quickstart.md validation — follow quickstart.md from scratch, verify setup, configuration, first run, CLI commands, and review UI all work
- [ ] T074 Code cleanup — remove dead code, verify all `__init__.py` exports are correct, ensure consistent import style throughout

---

## Dependencies and Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational)**: Depends on Phase 1 — BLOCKS all user stories
- **Phase 3 (US1)**: Depends on Phase 2 — MVP deliverable
- **Phase 4 (US2)**: Depends on Phase 2 + US1 (flow engine, review routes)
- **Phases 5–7 (US3, US4, US5)**: Depend on Phase 2 + US2 (plan+execute pipeline). Can proceed in parallel with each other.
- **Phase 8 (US6)**: Depends on Phase 2 + US2 (execution infrastructure). Can proceed in **parallel with US3–US5** — no dependency on playbooks.
- **Phase 9 (Polish)**: Depends on all desired user stories

### User Story Dependencies

```text
Phase 1 (Setup)
    │
Phase 2 (Foundation)
    │
Phase 3 (US1: Diagnosis MVP)
    │
Phase 4 (US2: Plan + Execute)
    ├────────────┼────────────┼────────────┐
Phase 5 (US3)  Phase 6 (US4)  Phase 7 (US5)  Phase 8 (US6)  ← all parallel
    │            │              │              │
    └────────────┴──────────────┴──────────────┘
                        │
                  Phase 9 (Polish)
```

### Within Each User Story

- Models and protocols before services
- Services before flow states
- Flow states before engine methods
- Engine methods before routes and UI
- Routes and UI before CLI integration

### Parallel Opportunities

- **Phase 1**: T003, T004 can run in parallel
- **Phase 2**: T005, T006, T007, T009, T011 can all run in parallel (no cross-dependencies); T016, T017, T018, T020 can run in parallel once T008 completes; T019 can run once T014 completes; T022 can run once T016 and T017 complete
- **Phase 3 (US1)**: T023, T024, T025, T026 can all run in parallel; T033, T034 can run in parallel
- **Phase 4 (US2)**: T036, T037, T038 can run in parallel; T047, T048 can run in parallel
- **Phases 5–8**: US3, US4, US5, US6 can all proceed in parallel (US6 depends only on US2, not on US3–US5)
- **Phase 9**: T069, T070, T071 can all run in parallel

---

## Implementation Strategy

### MVP First (US1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational
3. Complete Phase 3: US1 — Guided Diagnosis
4. **STOP AND VALIDATE**: Test diagnosis flow against a lab router (or mock gateway from T019)
5. Deliver diagnosis-only tool

### Incremental Delivery

1. Setup + Foundation → skeleton running, test infrastructure available
2. US1 → diagnosis MVP → validate independently
3. US2 → plan + execution pipeline → validate with synthetic test playbook (T022)
4. US3 → first real playbook (Dual-WAN) → validate end-to-end
5. US4 + US5 + US6 → additional domains and resilience (can parallelize all three)
6. Polish → production readiness

---

## Analysis Fixes Applied

This task list incorporates all fixes from the analysis report:

| # | Fix | Resolution |
|---|-----|------------|
| 1 | Missing models | `ProblemInput`, `ConvergeResult`, `LogEntry`, `RollbackPlan` added to T008 scope and data-model.md |
| 2 | Missing Playbook Protocol task | Added T017 |
| 3 | Missing mock RouterGateway task | Added T019 |
| 4 | Missing session persistence task | Added T013 |
| 5 | Multi-playbook disambiguation | Added to T029 (ConvergeState) scope |
| 6 | Parallel conflict T050/T051 | Removed `[P]` from T051, explicit dependency on T050 (same file) |
| 7 | Parallel conflict T056/T057 | Removed `[P]` from T057, explicit dependency on T056 (same file) |
| 8 | Dependency diagram error | Updated diagram — US6 parallel with US3–US5 |
| 9 | US2 testability gap | Added T022 (synthetic test capsule/playbook) |
| 10 | Spec alignment (ActionPlan fields) | `target_router_fingerprint` and `expires_at` added to `ActionPlan` in data-model.md and T008/T037/T040 scopes |
| 11 | AuditLedger call-site integration | Explicit `ledger.record()` integration noted in T012, T031, T041, T064 |
| 12 | Router unreachable at session start | Explicit handling added to T031 scope |

---

## Notes

- [P] tasks = different files, no dependencies between them
- [Story] label maps task to specific user story for traceability
- Each user story checkpoint is a valid stopping point for delivery
- Commit after each task or logical group of parallel tasks
- All capsule implementations follow the same pattern: parameterized constructor, `apply()` → `RouterCommandSpec` list, `inverse()` → `RouterCommandSpec` list, comment-tag targeting
- Task count: 74 (was 70; added T013, T017, T019, T022)
