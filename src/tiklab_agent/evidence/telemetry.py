"""TelemetryCollector — parallel RouterCommandSpec dispatch for interface, routes, mangle, NAT, etc."""

from datetime import datetime

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.models import TelemetryRecord, TelemetrySpec
from tiklab_agent.routeros.gateway import RouterGateway


# Standard telemetry commands for RouterOS diagnosis
TELEMETRY_SPEC = TelemetrySpec(
    topics=[
        "interface_status",
        "route_table",
        "mangle_rules",
        "nat_rules",
        "connection_tracking",
        "queue_stats",
    ],
    commands=[
        RouterCommandSpec(command="/interface print stats"),
        RouterCommandSpec(command="/ip route print"),
        RouterCommandSpec(command="/ip firewall mangle print detail"),
        RouterCommandSpec(command="/ip firewall nat print detail"),
        RouterCommandSpec(command="/ip firewall connection print where protocol=tcp"),
        RouterCommandSpec(command="/queue simple print"),
    ],
)


async def collect_telemetry(gateway: RouterGateway) -> list[TelemetryRecord]:
    """Run telemetry commands in parallel and return TelemetryRecord list."""
    spec = TELEMETRY_SPEC
    results = await gateway.run_many(spec.commands)
    records: list[TelemetryRecord] = []
    for i, (topic, result) in enumerate(zip(spec.topics, results)):
        records.append(
            TelemetryRecord(
                topic=topic,
                raw_output=result.raw_output if result.success else "",
                parsed=None,
                collected_at=datetime.now(),
            )
        )
    return records
