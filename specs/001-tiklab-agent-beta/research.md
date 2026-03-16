# Research: TikLabAgent Beta

**Branch**: `001-tiklab-agent-beta` | **Date**: 2026-03-15  
**Input**: `specs/001-tiklab-agent-beta/spec.md`, `docs/OPERATING_MODEL.md`

## 1. Core Dependencies

### Python 3.13+

Required by constitution. Provides modern typing features (`type` statement, `int | None` syntax), improved asyncio performance, and the `tomllib` stdlib module for config parsing.

### FastAPI

Serves two roles: (1) the local operator review UI with server-rendered Jinja2 templates, and (2) the programmatic API surface for session management, approval, and audit queries. Selected per operating model §1 and §18.

- Use `fastapi[standard]` which bundles uvicorn, jinja2, and python-multipart.
- The review UI is server-rendered — no frontend build step, no SPA framework.
- Starlette's `Request.state` can carry `SessionContext` through the request lifecycle.

### Pydantic v2

All domain models, settings, and structured outputs. Selected per constitution Principle VIII.

- `BaseModel` for all entities.
- `BaseSettings` for application configuration (router credentials, LLM API keys, timeouts).
- `model_validator` for cross-field constraints (e.g., `max_disconnect_seconds` required when `connectivity_impact == expected_transient_disconnect`).
- `TypeAdapter` for runtime validation of dynamic playbook outputs.

### PydanticAI

Reasoning layer for three constrained agents (IntentAgent, HypothesisAgent, AdvisoryAgent). Selected per operating model §7 and constitution Principle III.

- Each agent uses `Agent[DepsType, ResultType]` with a Pydantic model as `ResultType` for strictly typed outputs.
- System prompts define the agent's role and constraints.
- Tool functions provide evidence access within the reasoning call.
- The agent does not control state transitions — it returns typed results that deterministic code evaluates.

**Key constraint**: PydanticAI agents must never emit `RouterCommandSpec` objects or modify `SessionContext` directly. They return ranking/analysis results that flow back to the deterministic engine.

### Scrapli

Async SSH/CLI transport to RouterOS. Selected per operating model §1 as the primary beta transport.

- Use `scrapli[asyncssh]` for the async transport.
- `AsyncScrapli` provides `send_command`, `send_commands`, `send_config` over SSH.
- RouterOS uses a flat CLI (not Cisco-style config mode), so `send_command` is the primary method.
- Scrapli handles prompt detection, timeouts, and session lifecycle.

**RouterOS-specific considerations**:
- RouterOS prompt pattern: `[admin@MikroTik] >` (varies by username and system identity).
- Export commands: `/export compact` for full config, section exports for targeted snapshots.
- Print commands: `/ip route print`, `/ip firewall mangle print detail`, etc.
- Scrapli's `platform` should be set to `mikrotik_routeros` (community platform via `scrapli_community`).

### aiosqlite

Async SQLite wrapper for the AuditLedger and run journal persistence. Selected per operating model §1 (SQLite as durable truth store).

- Simple key-value or structured table storage for audit entries.
- No ORM — direct SQL with Pydantic model serialization.
- Schema managed by application startup migration (single-file schema, no migration framework in beta).

## 2. Technical Decisions

### State Machine Implementation

The DynamicFlowEngine implements a state machine with 7 states (ExploreMode, ConvergeMode, PendingApproval, ActMode, ReconnectPending, RecoverMode, AdvisoryMode). Options considered:

1. **Enum + match dispatch (chosen)**: `FlowPhase` enum with explicit transition guards in `transitions.py`. Simple, transparent, easy to test. Each transition is a function that validates preconditions and returns the next phase or raises.
2. **Third-party state machine library (rejected)**: Libraries like `transitions` or `statemachine` add indirection without proportional benefit for a 7-state system. The operating model's state diagram is small enough to implement directly.

### Evidence Collection Strategy

Evidence is collected by the `EvidenceCollector` which dispatches to `TelemetryCollector` and `ProbeRunner`. Collection is async and parallelizable where commands are independent.

- **Config export**: Single `/export compact` call, stored as a text artifact.
- **Telemetry**: Parallel `send_command` calls for route table, interface status, mangle rules, NAT rules, connection tracking summary, queue stats.
- **Probes**: Sequential or parallel ping/traceroute commands via RouterOS CLI (`/tool ping`, `/tool traceroute`).
- **Logs**: `/log print` with topic and time filters.

Each evidence item is wrapped in an `EvidenceItem` model with `source`, `timestamp`, `collection_method`, and `raw_output`. The raw output is parsed into structured form by domain-specific parsers in each playbook.

### Playbook Matching

The `PlaybookRegistry` holds all registered playbooks. When `ConvergeMode` begins, the registry returns all playbooks whose `supports(intent)` returns True. If multiple match, evidence-based disambiguation selects the best fit (the playbook whose evidence requirements are most completely satisfied and whose hypothesis confidence is highest).

This avoids a single `if-elif` dispatch and allows future playbooks to be registered without modifying the engine.

### Capsule Inverse Step Design

Each `ActionCapsule` must define `inverse()` that returns the exact `RouterCommandSpec` list needed to undo the `apply()` commands. The inverse is computed at plan compilation time (not at rollback time) so it can be included in the review artifact.

For beta capsules:
- `AddMangleRule` → inverse is `RemoveMangleRule` targeting the rule by its comment tag.
- `UpdateRouteDistance` → inverse restores the original distance value (captured in `before_snapshots`).
- `InsertFirewallRule` → inverse is `RemoveFirewallRule` by comment tag.
- `RepairHotspotProfile` → inverse restores the original profile values.
- `AssignExistingUserToGroup` → inverse restores the original group assignment.

Comment-based targeting: Every capsule that adds or modifies a rule uses a unique comment tag (e.g., `tiklab:<session_id>:<capsule_id>`) so the inverse can target exactly the right rule without positional ambiguity.

### Router Identity Verification

`RouterIdentity` is captured at session start via `/system identity print`, `/system routerboard print`, and `/system resource print`. The fingerprint combines `identity`, `serial-number`, `board-name`, and `version`.

After reconnect, the same commands are re-executed and the result compared. Any mismatch → `AdvisoryMode`.

### Approval Binding

`plan_hash` is a SHA-256 of the serialized `ActionPlan` (using `model_dump_json` for deterministic serialization). `router_fingerprint` is a SHA-256 of the serialized `RouterIdentity`. Both are stored in the `ApprovalTicket` and verified at preflight.

## 3. Risk Analysis

| Risk | Impact | Mitigation |
|------|--------|------------|
| Scrapli prompt detection fails on non-standard RouterOS prompts | Evidence collection hangs or returns garbage | Custom prompt pattern in ScrapliRouterGateway; connection test at session start with timeout |
| PydanticAI hallucination in hypothesis ranking | False confidence in wrong hypothesis | HypothesisRanker constrained to rank provided hypotheses only, never generate new ones; confidence capped by evidence coverage |
| RouterOS command output format varies between versions | Parser failures → incomplete evidence | Parsers use lenient parsing with fallback to raw text; missing fields reduce confidence, don't crash |
| SSH session drops during evidence collection (not execution) | Partial evidence → unreliable diagnosis | EvidenceCollector retries individual commands; partial evidence is marked and confidence reduced |
| Approval expiry race condition | Operator approves at the exact boundary | Server-side expiry check with clock skew tolerance (±5s) |
| Inverse step targets wrong rule (positional ambiguity) | Rollback modifies unrelated config | Comment-based targeting with unique session+capsule tags; preflight verifies comment tag exists |
| SQLite write contention under concurrent sessions | Audit entries lost | Beta is single-session; SQLite WAL mode provides adequate concurrency for future multi-session |

## 4. Dependency Versions (Minimum)

| Package | Minimum | Notes |
|---------|---------|-------|
| python | 3.13 | Constitution requirement |
| fastapi | 0.115+ | With Jinja2 template support |
| pydantic | 2.9+ | BaseModel, BaseSettings, model_validator |
| pydantic-ai | 0.1+ | Agent with typed results |
| scrapli | 2024.7+ | Async transport, community platforms |
| scrapli-community | 2024.7+ | `mikrotik_routeros` platform |
| asyncssh | 2.17+ | Async SSH transport for Scrapli |
| aiosqlite | 0.20+ | Async SQLite |
| jinja2 | 3.1+ | Server-rendered templates |
| uvicorn | 0.30+ | ASGI server |
| pytest | 8.0+ | Test runner |
| pytest-asyncio | 0.24+ | Async test support |

## 5. Out of Scope for Research

The following were explicitly excluded per constitution and operating model:

- Vector databases, RAG pipelines, embedding models
- Multi-router coordination or topology discovery
- RouterOS API transport (beta uses SSH/CLI only)
- Frontend JavaScript frameworks (server-rendered UI only)
- Container orchestration (local execution only in beta)
- Authentication/authorization for the operator UI (single local operator in beta)
