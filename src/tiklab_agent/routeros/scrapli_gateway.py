"""Scrapli-based RouterGateway implementation for RouterOS."""

import asyncio
import time
from datetime import datetime

from scrapli.exceptions import (
    ScrapliCommandFailure,
    ScrapliConnectionError,
    ScrapliTimeout,
)
from scrapli_community.mikrotik.routeros.async_driver import AsyncMikrotikRouterOSDriver

from tiklab_agent.config import RouterConnection
from tiklab_agent.domain.commands import RouterCommandResult, RouterCommandSpec
from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import (
    LogEntry,
    ProbeResult,
    ProbeSpec,
    TelemetryRecord,
    TelemetrySpec,
)
from tiklab_agent.log import get_logger
from tiklab_agent.routeros.gateway import (
    RouterCommandError,
    RouterConnectionError,
    RouterTimeoutError,
)

logger = get_logger("routeros.scrapli_gateway")

# Connection retry configuration
CONNECT_RETRY_ATTEMPTS = 3
CONNECT_RETRY_BASE_DELAY = 2.0
CONNECT_RETRY_MAX_DELAY = 10.0


class ScrapliRouterGateway:
    """Async Scrapli transport for RouterOS over SSH/CLI."""

    def __init__(self, connection: RouterConnection) -> None:
        self._connection = connection
        self._driver: AsyncMikrotikRouterOSDriver | None = None

    async def connect(self) -> None:
        """Establish SSH session to the router with retry and exponential backoff."""
        last_error: Exception | None = None
        for attempt in range(1, CONNECT_RETRY_ATTEMPTS + 1):
            try:
                self._driver = AsyncMikrotikRouterOSDriver(
                    host=self._connection.host,
                    port=self._connection.port,
                    auth_username=self._connection.username,
                    auth_password=self._connection.password or "",
                    auth_private_key=self._connection.ssh_key_path or "",
                    timeout_socket=self._connection.connect_timeout,
                    timeout_transport=self._connection.connect_timeout,
                    transport="asyncssh",
                )
                await self._driver.open()
                logger.info(
                    "connect_success",
                    extra={"host": self._connection.host, "attempt": attempt},
                )
                return
            except (ScrapliConnectionError, ScrapliTimeout) as e:
                last_error = e
                logger.warning(
                    "connect_retry",
                    extra={
                        "host": self._connection.host,
                        "attempt": attempt,
                        "error": str(e),
                    },
                )
                if attempt < CONNECT_RETRY_ATTEMPTS:
                    delay = min(
                        CONNECT_RETRY_BASE_DELAY * (2 ** (attempt - 1)),
                        CONNECT_RETRY_MAX_DELAY,
                    )
                    await asyncio.sleep(delay)
        if last_error:
            if isinstance(last_error, ScrapliTimeout):
                raise RouterTimeoutError(str(last_error)) from last_error
            raise RouterConnectionError(str(last_error)) from last_error

    async def disconnect(self) -> None:
        """Cleanly close the SSH session. Handles unexpected errors during teardown."""
        if self._driver:
            try:
                await self._driver.close()
            except Exception as e:
                logger.warning(
                    "disconnect_error",
                    extra={"host": self._connection.host, "error": str(e)},
                )
            finally:
                self._driver = None

    async def is_connected(self) -> bool:
        """Check if the SSH session is alive."""
        if not self._driver:
            return False
        try:
            return self._driver.isalive()
        except Exception:
            return False

    async def run(self, command: RouterCommandSpec) -> RouterCommandResult:
        """Execute a single command and return the result. Graceful degradation on errors."""
        if not self._driver:
            raise RouterConnectionError("Not connected")
        start = time.perf_counter()
        try:
            response = await self._driver.send_command(
                command.command,
                timeout_ops=command.timeout_seconds,
                failed_when_contains=command.error_patterns or None,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            success = not response.failed
            if response.failed:
                logger.debug(
                    "command_failed",
                    extra={
                        "command": command.command[:80],
                        "error": str(response),
                    },
                )
            return RouterCommandResult(
                command=command,
                raw_output=response.result,
                success=success,
                error_message=str(response) if response.failed else None,
                elapsed_ms=elapsed_ms,
            )
        except ScrapliTimeout as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            logger.warning(
                "command_timeout",
                extra={"command": command.command[:80], "error": str(e)},
            )
            raise RouterTimeoutError(str(e)) from e
        except ScrapliConnectionError as e:
            logger.warning("command_connection_lost", extra={"error": str(e)})
            raise RouterConnectionError(str(e)) from e
        except ScrapliCommandFailure as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            logger.warning(
                "command_failure",
                extra={"command": command.command[:80], "error": str(e)},
            )
            return RouterCommandResult(
                command=command,
                raw_output=getattr(e, "result", "") or "",
                success=False,
                error_message=str(e),
                elapsed_ms=elapsed_ms,
            )
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            logger.warning(
                "command_unexpected_error",
                extra={"command": command.command[:80], "error": str(e)},
            )
            return RouterCommandResult(
                command=command,
                raw_output="",
                success=False,
                error_message=str(e),
                elapsed_ms=elapsed_ms,
            )

    async def run_many(self, commands: list[RouterCommandSpec]) -> list[RouterCommandResult]:
        """Execute multiple commands sequentially."""
        results: list[RouterCommandResult] = []
        for cmd in commands:
            result = await self.run(cmd)
            results.append(result)
            if not result.success and cmd.error_patterns:
                break
        return results

    async def export_compact(self) -> str:
        """Run /export compact and return the full output."""
        spec = RouterCommandSpec(command="/export compact show-sensitive")
        result = await self.run(spec)
        if not result.success:
            raise RouterCommandError(result.error_message or "Export failed")
        return result.raw_output

    async def fetch_logs(self, limit: int = 200) -> list[LogEntry]:
        """Fetch recent log entries from /log print."""
        spec = RouterCommandSpec(command=f"/log print without-paging where lines={limit}")
        result = await self.run(spec)
        if not result.success:
            return []
        entries: list[LogEntry] = []
        for line in result.raw_output.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("Columns:"):
                continue
            parts = line.split(" ", 2)
            if len(parts) >= 3:
                try:
                    ts = datetime.fromisoformat(parts[0].replace("jan", "01").replace("feb", "02"))
                except (ValueError, IndexError):
                    ts = datetime.now()
                entries.append(
                    LogEntry(
                        timestamp=ts,
                        topic=parts[1] if len(parts) > 1 else "",
                        message=parts[2] if len(parts) > 2 else line,
                    )
                )
        return entries

    async def collect_telemetry(self, spec: TelemetrySpec) -> list[TelemetryRecord]:
        """Run telemetry collection commands and return structured records."""
        records: list[TelemetryRecord] = []
        results = await self.run_many(spec.commands)
        for i, (topic, result) in enumerate(zip(spec.topics, results)):
            records.append(
                TelemetryRecord(
                    topic=topic,
                    raw_output=result.raw_output,
                    parsed=None,
                    collected_at=datetime.now(),
                )
            )
        return records

    async def probe(self, spec: ProbeSpec) -> ProbeResult:
        """Run a targeted probe via RouterOS CLI."""
        if spec.probe_type == "ping":
            cmd = f"/tool ping address={spec.target} count={spec.count}"
            if spec.source_interface:
                cmd += f" interface={spec.source_interface}"
        elif spec.probe_type == "traceroute":
            cmd = f"/tool traceroute address={spec.target}"
        else:
            return ProbeResult(
                spec=spec,
                success=False,
                raw_output="Unsupported probe type",
            )
        router_spec = RouterCommandSpec(
            command=cmd,
            timeout_seconds=spec.timeout_seconds,
        )
        result = await self.run(router_spec)
        if not result.success:
            return ProbeResult(
                spec=spec,
                success=False,
                raw_output=result.raw_output or result.error_message or "",
            )
        loss = 100.0
        sent = spec.count
        recv = 0
        avg_ms: float | None = None
        for line in (result.raw_output or "").split("\n"):
            if "packet loss" in line.lower() or "received" in line.lower():
                try:
                    parts = line.split()
                    for j, p in enumerate(parts):
                        if p.isdigit() and j > 0:
                            recv = int(p)
                            break
                    if "packet loss" in line:
                        for p in line.replace("%", " ").split():
                            try:
                                loss = float(p)
                                break
                            except ValueError:
                                pass
                except (ValueError, IndexError):
                    pass
        if sent > 0:
            loss = 100.0 * (1 - recv / sent)
        return ProbeResult(
            spec=spec,
            success=recv > 0,
            packets_sent=sent,
            packets_received=recv,
            loss_percent=loss,
            avg_latency_ms=avg_ms,
            raw_output=result.raw_output or "",
        )

    async def fetch_identity(self) -> RouterIdentity:
        """Fetch system identity for fingerprinting."""
        results = await self.run_many(
            [
                RouterCommandSpec(command="/system identity print"),
                RouterCommandSpec(command="/system resource print"),
                RouterCommandSpec(command="/system routerboard print"),
            ]
        )
        identity = "unknown"
        version = "unknown"
        serial = None
        board = None
        arch = None
        if results and results[0].success:
            for line in results[0].raw_output.split("\n"):
                if "name:" in line.lower():
                    identity = line.split(":", 1)[-1].strip()
                    break
        if len(results) > 1 and results[1].success:
            for line in results[1].raw_output.split("\n"):
                if "version:" in line.lower():
                    version = line.split(":", 1)[-1].strip()
                    break
                if "architecture-name:" in line.lower():
                    arch = line.split(":", 1)[-1].strip()
        if len(results) > 2 and results[2].success:
            for line in results[2].raw_output.split("\n"):
                if "serial-number:" in line.lower():
                    serial = line.split(":", 1)[-1].strip()
                    break
                if "model:" in line.lower():
                    board = line.split(":", 1)[-1].strip()
                    break
        return RouterIdentity(
            identity=identity,
            serial_number=serial,
            board_name=board,
            version=version,
            architecture=arch,
        )

    async def wait_for_reconnect(self, timeout_s: int) -> bool:
        """Attempt to re-establish SSH session within timeout."""
        if self._driver:
            await self._driver.close()
            self._driver = None
        deadline = time.perf_counter() + timeout_s
        while time.perf_counter() < deadline:
            try:
                await self.connect()
                return True
            except (RouterConnectionError, RouterTimeoutError):
                await asyncio.sleep(2)
        return False

    async def create_backup(self, name: str) -> str:
        """Run /system backup save and return the backup filename."""
        spec = RouterCommandSpec(command=f'/system backup save name="{name}"')
        result = await self.run(spec)
        if not result.success:
            raise RouterCommandError(result.error_message or "Backup failed")
        return name
