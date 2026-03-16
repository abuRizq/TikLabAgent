# Implementation Plan: TikLabAgent Beta

**Branch**: `001-tiklab-agent-beta` | **Date**: 2026-03-15 | **Spec**: `specs/001-tiklab-agent-beta/spec.md`  
**Input**: Feature specification from `specs/001-tiklab-agent-beta/spec.md`

## Summary

Build the beta runtime for TikLabAgent — an autonomous RouterOS operations agent that diagnoses router issues from multi-source evidence, compiles bounded Action Plans from pre-modeled capsules, and executes them only after explicit human approval with reconnect-aware monitoring and deterministic rollback. The beta covers three playbook domains (Dual-WAN repair, hotspot recovery, user access repair) with a diagnosis-only MVP (US1) as the first deliverable slice.

The system is a Python 3.13+ async application using FastAPI for the operator surface, PydanticAI for constrained reasoning, Scrapli for RouterOS SSH transport, and SQLite for audit persistence. All domain state flows through Pydantic v2 models. Deterministic code owns every state transition; AI is confined to intent normalization, hypothesis ranking, and advisory generation.

## Technical Context

**Language/Version**: Python 3.13+  
**Primary Dependencies**: FastAPI, Pydantic v2, PydanticAI, Scrapli (asyncssh transport), aiosqlite  
**Storage**: SQLite (audit ledger, run journals) + local filesystem (export baselines, backup artifacts, session evidence)  
**Testing**: pytest + pytest-asyncio, lab RouterOS instances (CHR or hardware)  
**Target Platform**: Linux server or Windows workstation with SSH access to RouterOS  
**Project Type**: Async service with CLI entry point and local review UI  
**Performance Goals**: Single-router operation; evidence collection and diagnosis within 60s for typical cases; execution latency bounded by router response time  
**Constraints**: No RAG/vector memory; no multi-router; no management path migration during execution; all capsules must have deterministic inverses  
**Scale/Scope**: Single operator, single router, 3 playbook domains, ~20 core modules

## Constitution Check

*GATE: Must pass before implementation. Re-check after data model design.*

| # | Principle | Status | Notes |
|---|-----------|--------|-------|
| I | Dynamic Flow, Not Pipeline | PASS | Flow engine implements ExploreMode ↔ ConvergeMode loop with field-constrained transitions, not a fixed pipeline. |
| II | Open Diagnosis, Closed Execution | PASS | Diagnosis may inspect any signal; execution confined to registered ActionCapsules. AdvisoryMode preserves diagnosis when no capsule fits. |
| III | AI Reasons, Deterministic Code Owns | PASS | PydanticAI used only for IntentNormalizer, HypothesisRanker, AdvisoryAgent. State machine, plan compilation, approval, execution, rollback in deterministic code. |
| IV | Human Approval Boundary | PASS | PendingApproval state with plan_hash + router_fingerprint + expiry binding. Preflight drift check before first mutation. |
| V | Evidence-First, Multi-Source | PASS | EvidenceCollector aggregates config, telemetry, probes, logs. Logs are corroborating only. Contradictions trigger re-exploration. |
| VI | Bounded Reversible Actions | PASS | Every capsule defines inverse_steps, post_checks, connectivity_impact, target_selector. RouterCommandSpec throughout. |
| VII | Honest Recovery | PASS | Rollback only with verified session. ReconnectPending with identity verification. Timeout → AdvisoryMode, not blind retry. |
| VIII | Typed Contracts Throughout | PASS | All entities are Pydantic v2 models. Protocol interfaces for system boundaries. No ad-hoc dictionaries. |

## Project Structure

### Documentation (this feature)

```text
specs/001-tiklab-agent-beta/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── flow-engine.md
│   ├── router-gateway.md
│   ├── playbook.md
│   └── action-capsule.md
└── tasks.md
```

### Source Code (repository root)

```text
src/tiklab_agent/
├── __init__.py
├── app.py                          # FastAPI application factory
├── config.py                       # Settings via Pydantic BaseSettings
├── domain/
│   ├── __init__.py
│   ├── models.py                   # SessionContext, Intent, EvidenceBundle, Hypothesis, etc.
│   ├── enums.py                    # FlowPhase, ConnectivityImpact, RiskLevel, etc.
│   ├── commands.py                 # RouterCommandSpec, RouterCommandResult
│   └── identity.py                 # RouterIdentity, RouterFingerprint
├── flow/
│   ├── __init__.py
│   ├── engine.py                   # DynamicFlowEngine — state machine coordinator
│   ├── transitions.py             # Transition guards and validators
│   └── states.py                   # ExploreMode, ConvergeMode, ActMode, etc.
├── reasoning/
│   ├── __init__.py
│   ├── intent_agent.py             # IntentNormalizer — PydanticAI typed output
│   ├── hypothesis_agent.py         # HypothesisRanker — PydanticAI constrained ranking
│   └── advisory_agent.py           # AdvisoryAgent — PydanticAI advisory generation
├── routeros/
│   ├── __init__.py
│   ├── gateway.py                  # RouterGateway Protocol
│   └── scrapli_gateway.py          # ScrapliRouterGateway — async SSH/CLI transport
├── evidence/
│   ├── __init__.py
│   ├── collector.py                # EvidenceCollector — multi-source aggregator
│   ├── telemetry.py                # TelemetryCollector — counters, routes, state
│   └── probes.py                   # ProbeRunner — ping, latency, reachability
├── playbooks/
│   ├── __init__.py
│   ├── protocol.py                 # Playbook Protocol
│   ├── registry.py                 # PlaybookRegistry
│   ├── dual_wan.py                 # DualWanRepairPlaybook
│   ├── hotspot.py                  # HotspotRecoveryPlaybook
│   └── user_access.py              # UserAccessRepairPlaybook
├── actions/
│   ├── __init__.py
│   ├── capsule.py                  # ActionCapsule base + Protocol
│   ├── mangle.py                   # AddMangleRule, RemoveMangleRule
│   ├── route.py                    # UpdateRouteDistance
│   ├── firewall.py                 # InsertFirewallRule
│   ├── hotspot_caps.py             # RepairHotspotProfile
│   └── user_caps.py                # AssignExistingUserToGroup
├── planning/
│   ├── __init__.py
│   ├── compiler.py                 # PlanCompiler — diagnosis → ActionPlan
│   ├── review.py                   # PlanReviewBuilder — operator-facing artifacts
│   └── constraint.py               # ConstraintField — eligibility and safety checks
├── approval/
│   ├── __init__.py
│   └── controller.py               # ApprovalController — ticket lifecycle
├── execution/
│   ├── __init__.py
│   ├── executor.py                 # SafeExecutor — stepwise capsule execution
│   └── preflight.py                # Preflight drift checker
├── health/
│   ├── __init__.py
│   └── checks.py                   # HealthCheckEngine — post-apply verification
├── rollback/
│   ├── __init__.py
│   ├── orchestrator.py             # RollbackOrchestrator — inverse capsule sequencing
│   └── reconnect.py                # ReconnectController — identity-verified reconnect
├── review/
│   ├── __init__.py
│   ├── router.py                   # FastAPI review routes
│   └── templates/                  # Jinja2 templates for server-rendered review UI
│       ├── base.html
│       ├── session.html
│       ├── diagnosis.html
│       ├── plan_review.html
│       └── execution.html
├── store/
│   ├── __init__.py
│   ├── sqlite.py                   # SQLite connection and schema management
│   ├── sessions.py                 # SessionContext save/load persistence
│   └── artifacts.py                # Filesystem artifact storage (exports, backups)
├── audit/
│   ├── __init__.py
│   └── ledger.py                   # AuditLedger — immutable event recording
└── cli/
    ├── __init__.py
    └── main.py                     # CLI entry point (uvicorn launcher + session start)

tests/
├── conftest.py                     # Shared fixtures (mock router, fake gateway)
├── mocks/
│   ├── __init__.py
│   ├── gateway.py                  # FakeRouterGateway — mock for integration tests
│   └── test_playbook.py            # TestCapsule, TestPlaybook — synthetic pipeline validation
├── unit/
│   ├── test_domain_models.py
│   ├── test_flow_transitions.py
│   ├── test_plan_compiler.py
│   ├── test_constraint_field.py
│   ├── test_approval_controller.py
│   └── test_rollback_orchestrator.py
├── integration/
│   ├── test_explore_converge_flow.py
│   ├── test_full_diagnosis_cycle.py
│   ├── test_plan_execute_cycle.py
│   ├── test_reconnect_cycle.py
│   └── test_rollback_cycle.py
└── contract/
    ├── test_router_gateway.py
    ├── test_playbook_protocol.py
    └── test_capsule_protocol.py
```

**Structure Decision**: Single-project layout following the operating model's suggested package structure (§6). The `src/tiklab_agent/` namespace contains all runtime code. The `review/` subpackage serves the FastAPI review UI with server-rendered Jinja2 templates (operating model §18 — prefer server-rendered over SPA). Tests are split by verification scope: unit tests for isolated logic, integration tests for multi-module flows against a mock gateway, contract tests for Protocol compliance.

## Complexity Tracking

> No constitution violations detected. All modules justified by operating model requirements.

| Decision | Justification |
|----------|---------------|
| 17 subpackages under `tiklab_agent/` | Each maps 1:1 to an operating model module (§6). No organizational-only packages — each contains runtime logic. |
| 3 PydanticAI reasoning agents | Constitution Principle III — AI confined to intent, hypothesis, advisory. No AI in state transitions, execution, or rollback. |
| Separate `planning/` and `execution/` | Constitution Principle IV — plan compilation is cleanly separated from execution to enforce the approval boundary. |
| `rollback/reconnect.py` as distinct module | Constitution Principle VII — reconnect logic is safety-critical and must not be tangled with normal execution flow. |
