"""RouterGateway protocol and typed exceptions."""

from typing import Protocol

from tiklab_agent.domain.commands import RouterCommandSpec, RouterCommandResult
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    LogEntry,
    ProbeResult,
    ProbeSpec,
    TelemetryRecord,
    TelemetrySpec,
)


class RouterConnectionError(Exception):
    """Raised when SSH connection fails."""


class RouterCommandError(Exception):
    """Raised when a command execution fails."""


class RouterTimeoutError(Exception):
    """Raised when a command times out."""


class RouterGateway(Protocol):
    """Unified boundary for all RouterOS access."""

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
        """Execute multiple commands sequentially. Stop on critical error."""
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
        """Attempt to re-establish SSH session within timeout_s seconds."""
        ...

    async def create_backup(self, name: str) -> str:
        """Run /system backup save and return the backup filename."""
        ...
