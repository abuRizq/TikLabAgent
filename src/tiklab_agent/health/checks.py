"""HealthCheckEngine — run HealthCheck list against gateway."""

import re

from tiklab_agent.domain.commands import RouterCommandResult
from tiklab_agent.domain.models import HealthCheck
from tiklab_agent.routeros.gateway import RouterGateway


class HealthCheckResult:
    """Result of a single health check."""

    def __init__(
        self,
        description: str,
        passed: bool,
        raw_output: str,
        error: str | None = None,
    ) -> None:
        self.description = description
        self.passed = passed
        self.raw_output = raw_output
        self.error = error


async def run_health_checks(
    gateway: RouterGateway,
    checks: list[HealthCheck],
) -> list[HealthCheckResult]:
    """
    Run HealthCheck list against gateway.
    Match success_pattern/failure_pattern, return pass/fail per check.
    """
    results: list[HealthCheckResult] = []
    for check in checks:
        try:
            result = await gateway.run(check.check_command)
            raw = result.raw_output or ""
            passed = False
            if result.success:
                if re.search(check.success_pattern, raw, re.IGNORECASE | re.DOTALL):
                    passed = True
                if check.failure_pattern and re.search(
                    check.failure_pattern, raw, re.IGNORECASE | re.DOTALL
                ):
                    passed = False
            results.append(
                HealthCheckResult(
                    description=check.description,
                    passed=passed,
                    raw_output=raw,
                    error=result.error_message,
                )
            )
        except Exception as e:
            results.append(
                HealthCheckResult(
                    description=check.description,
                    passed=False,
                    raw_output="",
                    error=str(e),
                )
            )
    return results


def all_checks_passed(results: list[HealthCheckResult]) -> bool:
    """Return True if all health check results passed."""
    return all(r.passed for r in results)
