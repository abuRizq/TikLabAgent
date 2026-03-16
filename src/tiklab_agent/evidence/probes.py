"""ProbeRunner — ping, traceroute, DNS probes via RouterOS CLI."""

from tiklab_agent.domain.models import ProbeResult, ProbeSpec
from tiklab_agent.routeros.gateway import RouterGateway


class ProbeRunner:
    """Runs targeted probes (ping, traceroute, etc.) via RouterOS CLI."""

    def __init__(self, gateway: RouterGateway) -> None:
        self._gateway = gateway

    async def run(self, spec: ProbeSpec) -> ProbeResult:
        """Execute a probe and return ProbeResult."""
        return await self._gateway.probe(spec)
