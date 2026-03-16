---

## Analysis: tasks.md (Post-Refinement)

**Date**: 2026-03-15 | **Scope**: Cross-reference of updated tasks.md (74 tasks) against spec.md, data-model.md, plan.md, research.md, and contracts/

---

### 1. Functional Requirements Coverage

All 22 FRs from spec.md are covered by at least one task. No gaps.

| FR | Covered By | Status |
|-----|-----|-----|
| FR-001 (Intent normalization) | T023 | Covered |
| FR-002 (Async SSH via Scrapli) | T014, T015 | Covered |
| FR-003 (Multi-source evidence) | T024, T025, T026 | Covered |
| FR-004 (Hypothesis ranking) | T027 | Covered |
| FR-005 (Contradiction re-exploration) | T029, T030 | Covered |
| FR-006 (Advisory output) | T028, T029 | Covered |
| FR-007 (Capsule-only plans) | T037 | Covered |
| FR-008 (Approval binding) | T039 | Covered |
| FR-009 (Preflight drift check) | T040 | Covered |
| FR-010 (Stepwise execution) | T041 | Covered |
| FR-011 (Stop on critical failure) | T041 | Covered |
| FR-012 (Baseline + backup) | T041 | Covered |
| FR-013 (SQLite audit) | T010, T012 | Covered |
| FR-014 (Connectivity impact classification) | T016, T037 | Covered |
| FR-015 (ReconnectPending) | T063, T068 | Covered |
| FR-016 (Ordered rollback) | T064 | Covered |
| FR-017 (Review UI) | T032, T046, T033, T034, T047, T048 | Covered |
| FR-018 (DualWanRepairPlaybook) | T050–T055 | Covered |
| FR-019 (HotspotRecoveryPlaybook) | T056–T059 | Covered |
| FR-020 (UserAccessRepairPlaybook) | T060–T062 | Covered |
| FR-021 (Pydantic v2 models) | T008 | Covered |
| FR-022 (RouterCommandSpec) | T006, T016 | Covered |

---

### 2. Domain Model Coverage

All 30 models from data-model.md (§3–§16) are explicitly listed in T008's scope. The 4 models added during refinement (`ProblemInput`, `ConvergeResult`, `LogEntry`, `RollbackPlan`) are present. Configuration (§17) is handled by T009. SQLite schema (§18) is handled by T010.

**Status**: Complete — no missing models.

---

### 3. Contract Protocol Coverage

All 4 contract protocols are fully accounted for:

| Contract | Protocol Task | Implementation Tasks | Methods Covered |
|----------|---------------|----------------------|-----------------|
| DynamicFlowEngine | — (implemented directly) | T031, T045, T067 | All 7 methods |
| RouterGateway | T014 | T015 (Scrapli), T019 (Mock) | All 12 methods |
| Playbook | T017 | T054, T058, T061 (playbooks) | All 9 methods |
| ActionCapsule | T016 | T050–T053, T056–T057, T060 | All 11 methods |

---

### 4. Edge Case Coverage

All 6 edge cases from spec.md are addressed:

| Edge Case | Task | Coverage |
|-----------|------|----------|
| Router unreachable at session start | T031 | Explicit handling with graceful fallback to advisory |
| Evidence collection command error | T024 | "handles per-command errors gracefully" |
| Two playbooks claim same intent | T029 | Multi-playbook disambiguation via evidence-based confidence comparison |
| Problem outside all beta domains | T028, T029 | AdvisoryAgent + ConvergeState → ADVISORY_ONLY |
| Router reboots between approval and preflight | T040 | Preflight drift checker re-verifies RouterIdentity fingerprint |
| Inverse step fails during rollback | T064 | "stop and escalate on inverse failure" |

---

### 5. Previous Analysis Fixes Verification

All 12 fixes from the prior analysis have been applied:

| # | Fix | Status | Verification |
|---|-----|--------|--------------|
| 1 | Missing models | ✅ | `ProblemInput`, `ConvergeResult`, `LogEntry`, `RollbackPlan` in T008 scope and data-model.md |
| 2 | Playbook Protocol task | ✅ | T017 creates `src/tiklab_agent/playbooks/protocol.py` |
| 3 | Mock RouterGateway | ✅ | T019 creates `tests/mocks/gateway.py` with `FakeRouterGateway` |
| 4 | Session persistence | ✅ | T013 creates `src/tiklab_agent/store/sessions.py` |
| 5 | Multi-playbook disambiguation | ✅ | Added to T029 (ConvergeState) scope |
| 6 | Parallel conflict mangle.py | ✅ | T051 no longer `[P]`, explicit dependency on T050 |
| 7 | Parallel conflict hotspot_caps.py | ✅ | T057 no longer `[P]`, explicit dependency on T056 |
| 8 | Dependency diagram | ✅ | US6 shown parallel with US3–US5, not after |
| 9 | US2 testability | ✅ | T022 creates synthetic test capsule/playbook |
| 10 | ActionPlan field alignment | ✅ | `target_router_fingerprint` and `expires_at` in T008, T037, T040 |
| 11 | AuditLedger call-sites | ✅ | Explicit in T012, T031, T041, T064 |
| 12 | Router unreachable handling | ✅ | Explicit in T031 |

---

### 6. Parallel Conflict Check

No remaining same-file parallel conflicts. All `[P]`-marked task pairs target distinct files:

- Phase 1: T003 (`tests/conftest.py`) ∥ T004 (`ruff.toml`) ✅
- Phase 2: T005 (`enums.py`) ∥ T006 (`commands.py`) ∥ T007 (`identity.py`) ∥ T009 (`config.py`) ∥ T011 (`artifacts.py`) ✅
- Phase 3: T023 (`intent_agent.py`) ∥ T024 (`collector.py`) ∥ T025 (`telemetry.py`) ∥ T026 (`probes.py`) ✅
- Phase 4: T036 (`constraint.py`) ∥ T037 (`compiler.py`) ∥ T038 (`review.py`) ✅
- Phase 5: T050 (`mangle.py`) ∥ T052 (`route.py`) ∥ T053 (`firewall.py`); T051 correctly follows T050 ✅
- Phase 6: T056 (`hotspot_caps.py`) first, T057 follows ✅
- Phase 9: T069 (logging, cross-cutting) ∥ T070 (`scrapli_gateway.py`) ∥ T071 (`models.py`) ✅

---

### 7. Dependency Chain Integrity

All dependency chains validated. No circular dependencies, no missing transitive dependencies. Key chains verified:

- **Critical path**: T001 → T005/T006/T007 → T008 → T010 → T012/T013 → T014 → T015 → T029 → T031 → T045 → T067
- **US6 independence**: T063–T068 depend only on Phase 2 (T008, T012, T014, T016) and Phase 4 (T029, T030, T031, T041, T042) tasks — no dependency on US3/US4/US5 confirmed ✅
- **Cross-phase file extensions** (`states.py`, `transitions.py`, `engine.py`, `executor.py`, `router.py`, `main.py`): All later tasks depend on their predecessor tasks for the same file ✅

---

### 8. Diagram Accuracy

The dependency diagram correctly shows US6 (Phase 8) as parallel with US3–US5 (Phases 5–7), all branching from US2 (Phase 4). This matches the verified dependency structure.

---

### 9. New Issues Found

#### 9a. `Intent` type undefined in data model *(Medium)*

The Playbook contract (contracts/playbook.md lines 14, 31) imports and uses `Intent`:

```python
from tiklab_agent.domain.models import (..., Intent, ...)

def supports(self, intent: Intent) -> bool: ...
```

`PlaybookRegistry.match()` (contracts/playbook.md line 81) also takes `intent: Intent`.

However, data-model.md defines `IntentCandidate` and `IntentResult` — no standalone `Intent` type exists. At implementation time, T017 and T018 will encounter an undefined import.

**Impact**: T017 (Playbook Protocol) and T018 (PlaybookRegistry) will fail to compile unless resolved.

**Options**:
1. Add `Intent = IntentCandidate` type alias to `models.py` and T008 scope — minimal change, `IntentCandidate` carries `intent_type` which is what `supports()` checks.
2. Change the contract to use `IntentCandidate` directly.
3. Add a lightweight `Intent` model (just `intent_type: str`) and derive `IntentCandidate` from it.

**Recommendation**: Option 1 (type alias) — least disruptive, immediately resolves the import.

---

#### 9b. `plan.md` project structure drift *(Low)*

The plan.md project structure (lines 59–161) does not list the 4 files introduced during refinement:

| File | Task | Missing From |
|------|------|--------------|
| `src/tiklab_agent/playbooks/protocol.py` | T017 | plan.md `playbooks/` section |
| `src/tiklab_agent/store/sessions.py` | T013 | plan.md `store/` section |
| `tests/mocks/gateway.py` | T019 | plan.md `tests/` section |
| `tests/mocks/test_playbook.py` | T022 | plan.md `tests/` section |

**Impact**: Developers cross-referencing plan.md against tasks.md may be confused by files not in the project tree. Not a blocker — tasks.md is authoritative for implementation.

**Fix**: Update plan.md project structure to add these 4 files.

---

#### 9c. Missing `tests/mocks/` directory creation *(Low)*

T001 creates `tests/unit/`, `tests/integration/`, `tests/contract/` directories. T003 creates `tests/conftest.py`. But neither creates `tests/mocks/` — the directory that T019 and T022 write to.

**Impact**: T019 or T022 would need to create the directory themselves, or fail if they assume it exists.

**Fix**: Add `tests/mocks/` (with `__init__.py`) to T001's directory list.

---

#### 9d. Contract import path errors *(Low)*

Two minor import inaccuracies in contract files:

1. **contracts/flow-engine.md** line 16: `from tiklab_agent.domain.models import (..., ApprovalState, ...)` — but `ApprovalState` is defined in `tiklab_agent.domain.enums`, not `models`.
2. **contracts/playbook.md** line 14: `from tiklab_agent.domain.models import (..., Intent, ...)` — `Intent` is undefined (see issue 9a).

**Impact**: Contracts are reference documents, not executable code. Implementers following them literally would get import errors. Low risk since T017 and T014 will naturally correct imports during implementation.

---

#### 9e. Duplicate `CapsuleDefinition` validator scope *(Low)*

Both T016 and T071 describe implementing the `CapsuleDefinition` model validator (`max_disconnect_seconds` required when `connectivity_impact == EXPECTED_TRANSIENT_DISCONNECT`):

- **T016**: "CapsuleDefinition model validator (enforce max_disconnect_seconds when impact is EXPECTED_TRANSIENT_DISCONNECT)"
- **T071**: "CapsuleDefinition model validator (require max_disconnect_seconds when impact is EXPECTED_TRANSIENT_DISCONNECT)"

**Impact**: No functional issue — T016 implements it first (Phase 2), T071 is a hardening pass (Phase 9) that verifies and may extend. But the overlap could confuse implementers about where the validator lives.

**Recommendation**: Clarify that T016 implements the initial validator and T071 is a review/extension pass for all validators (ActionPlan, ApprovalTicket, CapsuleDefinition).

---

#### 9f. Playbook `__init__.py` merge risk under parallel phases *(Low)*

T055 (Phase 5), T059 (Phase 6), and T062 (Phase 7) all modify `src/tiklab_agent/playbooks/__init__.py` to register their respective playbooks. Since Phases 5–7 are described as parallel-capable, concurrent development would cause trivial merge conflicts on this file.

**Impact**: Not a design issue — merge conflicts on `__init__.py` registration lines are trivial to resolve. Worth noting for development workflow planning.

---

### 10. Success Criteria Traceability

All 8 success criteria from spec.md have task coverage:

| Criterion | Validation Path |
|-----------|----------------|
| SC-001 DiagnosisConvergenceRate ≥ 70% | T023–T031 (US1 pipeline) |
| SC-002 SafeApplySuccessRate ≥ 95% | T036–T049 (US2 pipeline) |
| SC-003 RollbackSuccessRate ≥ 95% | T064 (RollbackOrchestrator) |
| SC-004 ReconnectRecoverySuccessRate ≥ 90% | T063 (ReconnectController) |
| SC-005 UnsupportedCaseContainmentRate ≥ 99% | T028, T029 (advisory path) |
| SC-006 NovelCaseFalsePlanRate = 0% | T036 (ConstraintField), T029 (ConvergeState) |
| SC-007 PlanReviewMismatchRate < 5% | T038 (PlanReviewBuilder) |
| SC-008 ApprovalDriftInvalidationRate = 100% | T040 (preflight drift checker) |

---

### Summary

| Category | Result |
|----------|--------|
| Functional requirements (22) | All covered |
| Domain models (30) | All in T008 scope |
| Contract protocols (4) | All methods accounted for |
| Edge cases (6) | All addressed |
| Previous analysis fixes (12) | All verified |
| Parallel conflicts | None remaining |
| Dependency integrity | All chains valid |
| Diagram accuracy | Correct |
| New issues found | 6 (1 medium, 5 low) |

### Refinement Applied (2026-03-15)

All fixes from the analysis have been applied:

| # | Fix | Applied In |
|---|-----|------------|
| 1 | `Intent = IntentCandidate` type alias | data-model.md §6, T008 scope, spec.md Key Entities |
| 2 | `tests/mocks/` directory with `__init__.py` | T001 scope |
| 3 | Four new files in project structure | plan.md (protocol.py, sessions.py, gateway.py, test_playbook.py) |
| 4 | `ApprovalState` import from `enums` | contracts/flow-engine.md |
| 5 | T016 vs T071 validator ownership | T016 (initial implementation), T071 (review/audit pass) |

---

### Required Fix *(resolved)*

| # | Severity | Fix | Status |
|---|----------|-----|--------|
| 1 | Medium | Add `Intent` type alias | ✅ Applied |

### Advisory *(resolved)*

| # | Severity | Note | Status |
|---|----------|------|--------|
| 2 | Low | Update plan.md project structure | ✅ Applied |
| 3 | Low | Add `tests/mocks/` to T001 | ✅ Applied |
| 4 | Low | Contract import paths | ✅ Applied (flow-engine.md) |
| 5 | Low | T016 vs T071 validator ownership | ✅ Clarified |
| 6 | Low | `playbooks/__init__.py` merge risk | Noted for workflow planning |
