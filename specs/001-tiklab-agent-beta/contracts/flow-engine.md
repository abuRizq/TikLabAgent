# Contract: DynamicFlowEngine

**Source**: Operating model §3, §4, §5, §8

The flow engine is the central coordinator. It does not contain reasoning logic — it dispatches to collectors, rankers, compilers, and executors, then evaluates their typed results to determine the next state transition.

## Protocol

```python
from typing import Protocol

from tiklab_agent.domain.enums import ApprovalState
from tiklab_agent.domain.models import (
    SessionContext,
    ConvergeResult,
    ExecutionResult,
    ReconnectResult,
    RecoveryResult,
    ProblemInput,
)


class DynamicFlowEngine(Protocol):
    async def start_session(self, input: ProblemInput) -> SessionContext:
        """Create a new session, connect to the router, capture identity."""
        ...

    async def explore(self, ctx: SessionContext) -> None:
        """Collect multi-source evidence. Mutates ctx.evidence in place.
        May be called multiple times if contradictions are detected."""
        ...

    async def converge(self, ctx: SessionContext) -> ConvergeResult:
        """Generate hypotheses, rank them, determine DiagnosisReady/PlanReady.
        Returns ConvergeResult indicating outcome and next phase."""
        ...

    async def await_approval(self, ctx: SessionContext) -> ApprovalState:
        """Enter PendingApproval. Block until approved, rejected, or expired.
        Does not mutate router state."""
        ...

    async def execute(self, ctx: SessionContext) -> ExecutionResult:
        """Run preflight drift check, then execute capsules stepwise.
        Stops on first critical failure."""
        ...

    async def reconnect(self, ctx: SessionContext) -> ReconnectResult:
        """Wait for SSH reconnect within max_disconnect_seconds.
        Verify router identity after reconnect."""
        ...

    async def recover(self, ctx: SessionContext) -> RecoveryResult:
        """Apply inverse capsules in reverse order.
        Escalate to advisory if recovery itself fails."""
        ...
```

## State Transitions

```text
start_session() → ctx.phase = EXPLORE
explore()       → ctx.phase remains EXPLORE (may loop)
converge()      → ctx.phase = PENDING_APPROVAL | ADVISORY
                  (or back to EXPLORE if contradictions found)
await_approval()→ ctx.phase = ACT | ADVISORY | back to CONVERGE
execute()       → ctx.phase = RECONNECT_PENDING | RECOVER | terminal(success)
reconnect()     → ctx.phase = ACT | RECOVER | ADVISORY
recover()       → ctx.phase = terminal(recovered) | ADVISORY
```

## Invariants

- `explore()` never mutates router state.
- `converge()` never mutates router state.
- `await_approval()` never mutates router state.
- `execute()` only runs after a valid `ApprovalTicket` with matching `plan_hash` and `router_fingerprint`.
- `recover()` only runs when a verified session to the original router exists.
- Phase transitions are guarded by `transitions.py` — invalid transitions raise `InvalidTransitionError`.
