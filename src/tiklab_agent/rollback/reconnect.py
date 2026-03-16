"""ReconnectController — wait for SSH reconnect and verify router identity."""

import time

from tiklab_agent.domain.enums import ReconnectOutcome
from tiklab_agent.domain.models import ReconnectResult
from tiklab_agent.routeros.gateway import (
    RouterConnectionError,
    RouterGateway,
    RouterTimeoutError,
)


async def wait_for_reconnect(
    gateway: RouterGateway,
    timeout_s: int,
    expected_fingerprint: str,
) -> ReconnectResult:
    """
    Attempt to re-establish SSH session within timeout_s seconds.
    After reconnect, verify router identity matches expected_fingerprint.
    Returns ReconnectResult with outcome; escalates to ADVISORY on timeout or identity mismatch.
    """
    start = time.perf_counter()

    try:
        reconnected = await gateway.wait_for_reconnect(timeout_s)
        elapsed = time.perf_counter() - start

        if not reconnected:
            return ReconnectResult(
                outcome=ReconnectOutcome.TIMEOUT,
                attempts=1,
                elapsed_seconds=elapsed,
                identity_match=None,
                error=f"Reconnect timed out after {timeout_s}s",
            )

        identity = await gateway.fetch_identity()
        match = identity.fingerprint == expected_fingerprint
        if not match:
            return ReconnectResult(
                outcome=ReconnectOutcome.RECONNECTED_IDENTITY_MISMATCH,
                attempts=1,
                elapsed_seconds=elapsed,
                identity_match=False,
                error="Router identity does not match expected fingerprint",
            )

        return ReconnectResult(
            outcome=ReconnectOutcome.RECONNECTED_VERIFIED,
            attempts=1,
            elapsed_seconds=elapsed,
            identity_match=True,
        )
    except (RouterConnectionError, RouterTimeoutError) as e:
        return ReconnectResult(
            outcome=ReconnectOutcome.TIMEOUT,
            attempts=1,
            elapsed_seconds=time.perf_counter() - start,
            identity_match=None,
            error=str(e),
        )
    except Exception as e:
        return ReconnectResult(
            outcome=ReconnectOutcome.RECONNECTED_CHECK_FAILED,
            attempts=1,
            elapsed_seconds=time.perf_counter() - start,
            identity_match=None,
            error=str(e),
        )
