"""FakeRouterGateway for integration tests without a live router."""

from datetime import datetime

from tiklab_agent.domain.commands import RouterCommandResult, RouterCommandSpec
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    LogEntry,
    ProbeResult,
    ProbeSpec,
    TelemetryRecord,
    TelemetrySpec,
)
from tiklab_agent.routeros.gateway import RouterGateway


class FakeRouterGateway:
    """Mock RouterGateway with canned responses and configurable error injection."""

    def __init__(
        self,
        *,
        connected: bool = True,
        inject_connection_error: bool = False,
        inject_command_error: bool = False,
        export_content: str = "# fake export",
        log_entries: list[LogEntry] | None = None,
        identity: RouterIdentity | None = None,
    ) -> None:
        self._connected = connected
        self._inject_connection_error = inject_connection_error
        self._inject_command_error = inject_command_error
        self._export_content = export_content
        self._log_entries = log_entries or []
        self._identity = identity or RouterIdentity(
            identity="fake-router",
            serial_number="FAKE001",
            board_name="CHR",
            version="7.0",
        )
        self._commands_run: list[RouterCommandSpec] = []

    @property
    def commands_run(self) -> list[RouterCommandSpec]:
        return list(self._commands_run)

    async def connect(self) -> None:
        if self._inject_connection_error:
            from tiklab_agent.routeros.gateway import RouterConnectionError
            raise RouterConnectionError("Injected connection error")
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def is_connected(self) -> bool:
        return self._connected

    async def run(self, command: RouterCommandSpec) -> RouterCommandResult:
        self._commands_run.append(command)
        if self._inject_command_error:
            return RouterCommandResult(
                command=command,
                raw_output="",
                success=False,
                error_message="Injected command error",
                elapsed_ms=0,
            )
        return RouterCommandResult(
            command=command,
            raw_output=f"fake output for: {command.command}",
            success=True,
            error_message=None,
            elapsed_ms=1,
        )

    async def run_many(
        self, commands: list[RouterCommandSpec]
    ) -> list[RouterCommandResult]:
        results = []
        for cmd in commands:
            r = await self.run(cmd)
            results.append(r)
            if not r.success:
                break
        return results

    async def export_compact(self) -> str:
        return self._export_content

    async def fetch_logs(self, limit: int = 200) -> list[LogEntry]:
        return self._log_entries[:limit]

    async def collect_telemetry(
        self, spec: TelemetrySpec
    ) -> list[TelemetryRecord]:
        return [
            TelemetryRecord(
                topic=t,
                raw_output=f"fake telemetry {t}",
                collected_at=datetime.now(),
            )
            for t in spec.topics
        ]

    async def probe(self, spec: ProbeSpec) -> ProbeResult:
        return ProbeResult(
            spec=spec,
            success=True,
            packets_sent=spec.count,
            packets_received=spec.count,
            loss_percent=0.0,
            avg_latency_ms=5.0,
            raw_output="fake ping output",
        )

    async def fetch_identity(self) -> RouterIdentity:
        return self._identity

    async def wait_for_reconnect(self, timeout_s: int) -> bool:
        self._connected = True
        return True

    async def create_backup(self, name: str) -> str:
        return f"{name}.backup"
