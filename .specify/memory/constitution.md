# TikLabAgent Constitution

## Core Principles

### I. Dynamic Flow, Not Pipeline
TikLabAgent is a field-constrained operating loop, not a rigid linear pipeline. Phases define boundaries that prevent force scattering. The agent may return to evidence collection when contradictions appear. Maximum rigor applies when moving from diagnosis into execution. There is no fixed step count between problem and resolution.

### II. Open Diagnosis, Closed Execution
Diagnosis remains open-world: the agent may inspect any router signals needed to explain observed behavior, even before a supported playbook is confirmed. Execution remains closed-world: mutations occur only through bounded, pre-modeled Action Capsules with deterministic inverses. Lack of a matching capsule suppresses execution, never diagnosis. A valid diagnosis that cannot be safely executed is surfaced as advisory, not discarded.

### III. AI Reasons, Deterministic Code Owns
AI may reason, summarize, rank, and recommend. Deterministic code owns state transitions, plan compilation, approval enforcement, execution sequencing, reconnect handling, health checks, and rollback. PydanticAI may not bypass evidence requirements, invent unsupported execution paths, or force unfamiliar cases into the nearest available capsule set.

### IV. Human Approval Boundary (NON-NEGOTIABLE)
No mutating command executes without explicit human approval. Approval is bound to `plan_hash`, `router_fingerprint`, and a time-limited expiry window. A final preflight drift check must pass between approval and the first mutation. Any material plan change requires a newly compiled plan and a new approval cycle.

### V. Evidence-First, Multi-Source Diagnosis
Logs are corroborating evidence only. Any remediation decision requires multi-source evidence (config state, telemetry, probes, live router state). No single hypothesis is accepted when evidence conflicts. A single log entry is never sufficient for a remediation decision. PydanticAI ranks structured hypotheses; it does not generate free-form action text.

### VI. Bounded Reversible Actions
Every executable Action Capsule must have a deterministic inverse, target a bounded object or selector, define post-checks, and declare its connectivity impact class. Capsules that require broad raw-text config comparison are out of scope. Capsules emit structured `RouterCommandSpec` objects, not raw command strings.

### VII. Honest Recovery
The system recovers only when it can verify a session to the same router. Blind rollback when the router does not return is not promised. Expected transient disconnects must be declared by capsule contract before execution, not explained after failure. Reconnect timeout or identity mismatch escalates to operator intervention, not silent retry.

### VIII. Typed Contracts Throughout
Domain contracts, settings, session state, and all structured outputs use Pydantic v2 models, not ad-hoc dictionaries. Reasoning agents produce typed output validated by PydanticAI. Command execution uses structured `RouterCommandSpec` objects so review, approval, execution, and rollback remain transport-agnostic.

## Technology Constraints

- **Runtime**: Python 3.13+
- **API surface**: FastAPI
- **Domain contracts**: Pydantic v2
- **Reasoning layer**: PydanticAI with strictly typed outputs
- **RouterOS transport (beta)**: Async Scrapli over SSH/CLI
- **Durable store**: SQLite plus local filesystem artifacts
- **Knowledge retrieval (beta)**: None — no RAG, Qdrant, or vector memory in execution path
- **Config review model (beta)**: Action Plan review from Action Capsules and targeted snapshots, not whole-router semantic diff

## Safety and Execution Rules

1. Before any mutation: capture export baseline, create same-device emergency backup, capture targeted snapshots for every capsule selector, persist a run journal in SQLite.
2. Execution proceeds stepwise by capsule — one capsule or small deterministic batch at a time. Capsule preconditions are re-checked immediately before apply.
3. Unexpected disconnect is a critical failure. Expected transient disconnect moves to `ReconnectPending`; no further mutations until reconnect and identity verification succeed.
4. Stop immediately on the first critical failure.
5. Rollback hierarchy: inverse capsules in reverse order → playbook recovery capsules after verified reconnect → operator-approved binary backup restore on the same device.
6. Only connectivity impact classes `none` and `expected_transient_disconnect` are executable in beta. `management_path_change` and `unsafe_unknown` are advisory-only.

## Beta Boundaries

**In scope:** Single RouterOS router, guided diagnosis, open-world anomaly surfacing, human-approved execution, ActionCapsule-based interventions, reconnect-aware execution, Dual-WAN repair, existing hotspot recovery, existing user access repair.

**Out of scope:** Open-ended command generation, full autonomous remediation without approval, force-fitting novel cases into executable plans, multi-router topologies, BGP/OSPF, PPPoE full automation, external RADIUS, management path migration during execution, greenfield hotspot provisioning, broad user lifecycle automation, granular privilege architecture redesign, whole-router semantic diff, RAG/vector memory, metrics platform, deep UI polish.

**Beta inclusion rule:** A workflow belongs in beta only if the user impact is immediate and operationally visible, the blast radius is bounded and reviewable, success or failure is confirmable through health checks, rollback is deterministic and safe after reconnect, and any expected management disconnect is explicit, time-bounded, and verified.

## Governance

This constitution governs all TikLabAgent development. It supersedes conflicting guidance from any other source. Amendments require documentation, review against the operating model, and explicit ratification.

- All code changes must verify compliance with these principles.
- Complexity must be justified against the Dynamic Flow model.
- Refer to `docs/OPERATING_MODEL.md` for detailed runtime behavior, state machine definitions, interface contracts, and success metrics.

*Think freely, validate aggressively, act narrowly, reconnect deliberately, recover honestly.*

**Version**: 1.0.0 | **Ratified**: 2026-03-15 | **Last Amended**: 2026-03-15
