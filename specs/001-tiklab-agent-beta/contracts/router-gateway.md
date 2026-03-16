# Contract: RouterGateway

**Source**: Operating model §8, §16

The RouterGateway is the unified boundary for all RouterOS access. All evidence collection, command execution, probes, and reconnect attempts flow through this interface. The beta implementation is `ScrapliRouterGateway` using async SSH/CLI.

## Protocol

```python
from typing import Protocol

from tiklab_agent.domain.commands import RouterCommandSpec, RouterCommandResult
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    TelemetrySpec,
    TelemetryRecord,
    ProbeSpec,
    ProbeResult,
    LogEntry,
)


class RouterGateway(Protocol):
    async def connect(self) -> None:
        """Establish SSH session to the router. Raises on failure."""
        ...

    async def disconnect(self) -> None:
        """Cleanly close the SSH session."""
        ...

    async def is_connected(self) -> bool:
        """Check if the SSH session is alive."""
        ...

    async def run(self, command: RouterCommandSpec) -> RouterCommandResult:
        """Execute a single command and return the result."""
        ...

    async def run_many(
        self, commands: list[RouterCommandSpec]
    ) -> list[RouterCommandResult]:
        """Execute multiple commands sequentially. Stop on critical error
        if any command's error_patterns match."""
        ...

    async def export_compact(self) -> str:
        """Run /export compact and return the full output."""
        ...

    async def fetch_logs(self, limit: int = 200) -> list[LogEntry]:
        """Fetch recent log entries from /log print."""
        ...

    async def collect_telemetry(
        self, spec: TelemetrySpec
    ) -> list[TelemetryRecord]:
        """Run telemetry collection commands and return structured records."""
        ...

    async def probe(self, spec: ProbeSpec) -> ProbeResult:
        """Run a targeted probe (ping, traceroute, etc.) via RouterOS CLI."""
        ...

    async def fetch_identity(self) -> RouterIdentity:
        """Fetch system identity, board info, and version for fingerprinting."""
        ...

    async def wait_for_reconnect(self, timeout_s: int) -> bool:
        """Attempt to re-establish SSH session within timeout_s seconds.
        Returns True if reconnected, False if timeout."""
        ...

    async def create_backup(self, name: str) -> str:
        """Run /system backup save and return the backup filename."""
        ...
```

## Invariants

- Every command passes through `RouterCommandSpec` — no raw string execution.
- `run()` and `run_many()` never interpret command output semantically — they return raw results for the caller to parse.
- `wait_for_reconnect()` does not verify identity — the caller must call `fetch_identity()` separately after reconnect.
- `create_backup()` is a same-device operation only. The backup file remains on the router's filesystem.
- Connection failures raise typed exceptions (`RouterConnectionError`, `RouterCommandError`, `RouterTimeoutError`).

## ScrapliRouterGateway Notes

- Platform: `mikrotik_routeros` via `scrapli_community`.
- Transport: `asyncssh`.
- Prompt pattern: Dynamically detected from the initial login response.
- Command timeout: Configurable per `RouterCommandSpec.timeout_seconds`.
- Session recovery: `wait_for_reconnect()` closes the existing transport and opens a new one in a retry loop.
