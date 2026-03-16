"""EvidenceCollector — orchestrates telemetry and probes, wraps results in EvidenceBundle."""

import uuid
from datetime import datetime

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import EvidenceSource
from tiklab_agent.domain.models import (
    EvidenceBundle,
    EvidenceItem,
    ProbeSpec,
)
from tiklab_agent.evidence.probes import ProbeRunner
from tiklab_agent.evidence.telemetry import collect_telemetry
from tiklab_agent.log import get_logger
from tiklab_agent.routeros.gateway import RouterGateway

# Hotspot-specific evidence commands (bridge, hotspot, DHCP)
HOTSPOT_EVIDENCE_COMMANDS = [
    RouterCommandSpec(command="/interface bridge port print detail"),
    RouterCommandSpec(command="/ip hotspot print detail"),
    RouterCommandSpec(command="/ip hotspot profile print detail"),
    RouterCommandSpec(command="/ip dhcp-server print detail"),
    RouterCommandSpec(command="/ip address print"),
]
HOTSPOT_EVIDENCE_TOPICS = [
    "bridge_ports",
    "hotspot_server",
    "hotspot_profile",
    "dhcp_server",
    "ip_address",
]

# User access evidence (user list, groups, policies)
USER_ACCESS_EVIDENCE_COMMANDS = [
    RouterCommandSpec(command="/user print detail"),
    RouterCommandSpec(command="/user group print detail"),
]
USER_ACCESS_EVIDENCE_TOPICS = [
    "user_list",
    "user_group",
]

logger = get_logger("evidence.collector")


async def collect_evidence(gateway: RouterGateway) -> EvidenceBundle:
    """
    Collect multi-source evidence: config export, telemetry, probes, logs.
    Records missing sources and handles per-command errors gracefully.
    """
    bundle = EvidenceBundle(
        collection_started_at=datetime.now(),
        collection_completed_at=None,
        missing_sources=[],
    )
    logger.info("evidence_collection_started")

    # Config export
    try:
        export_output = await gateway.export_compact()
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.CONFIG_EXPORT,
                topic="config_export",
                raw_output=export_output,
                collected_at=datetime.now(),
                collection_method="export_compact",
            )
        )
    except Exception as e:
        logger.warning(
            "evidence_source_failed",
            extra={"source": "config_export", "error": str(e)},
        )
        bundle.missing_sources.append("config_export")
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.CONFIG_EXPORT,
                topic="config_export",
                raw_output="",
                collected_at=datetime.now(),
                collection_method="export_compact",
                error=str(e),
            )
        )

    # Telemetry
    try:
        records = await collect_telemetry(gateway)
        for rec in records:
            bundle.items.append(
                EvidenceItem(
                    id=str(uuid.uuid4()),
                    source=EvidenceSource.TELEMETRY,
                    topic=rec.topic,
                    raw_output=rec.raw_output,
                    collected_at=rec.collected_at,
                    collection_method="collect_telemetry",
                    structured_data={"parsed": rec.parsed} if rec.parsed else None,
                )
            )
    except Exception as e:
        logger.warning(
            "evidence_source_failed",
            extra={"source": "telemetry", "error": str(e)},
        )
        bundle.missing_sources.append("telemetry")
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.TELEMETRY,
                topic="telemetry",
                raw_output="",
                collected_at=datetime.now(),
                collection_method="collect_telemetry",
                error=str(e),
            )
        )

    # Hotspot-specific evidence (bridge, hotspot, DHCP)
    try:
        results = await gateway.run_many(HOTSPOT_EVIDENCE_COMMANDS)
        for topic, result in zip(HOTSPOT_EVIDENCE_TOPICS, results):
            bundle.items.append(
                EvidenceItem(
                    id=str(uuid.uuid4()),
                    source=EvidenceSource.COMMAND_OUTPUT,
                    topic=topic,
                    raw_output=result.raw_output if result.success else "",
                    collected_at=datetime.now(),
                    collection_method="hotspot_evidence",
                    error=result.error_message if not result.success else None,
                )
            )
    except Exception as e:
        bundle.missing_sources.append("hotspot_evidence")
        for topic in HOTSPOT_EVIDENCE_TOPICS:
            bundle.items.append(
                EvidenceItem(
                    id=str(uuid.uuid4()),
                    source=EvidenceSource.COMMAND_OUTPUT,
                    topic=topic,
                    raw_output="",
                    collected_at=datetime.now(),
                    collection_method="hotspot_evidence",
                    error=str(e),
                )
            )

    # User access evidence (user list, groups)
    try:
        results = await gateway.run_many(USER_ACCESS_EVIDENCE_COMMANDS)
        for topic, result in zip(USER_ACCESS_EVIDENCE_TOPICS, results):
            bundle.items.append(
                EvidenceItem(
                    id=str(uuid.uuid4()),
                    source=EvidenceSource.COMMAND_OUTPUT,
                    topic=topic,
                    raw_output=result.raw_output if result.success else "",
                    collected_at=datetime.now(),
                    collection_method="user_access_evidence",
                    error=result.error_message if not result.success else None,
                )
            )
    except Exception as e:
        bundle.missing_sources.append("user_access_evidence")
        for topic in USER_ACCESS_EVIDENCE_TOPICS:
            bundle.items.append(
                EvidenceItem(
                    id=str(uuid.uuid4()),
                    source=EvidenceSource.COMMAND_OUTPUT,
                    topic=topic,
                    raw_output="",
                    collected_at=datetime.now(),
                    collection_method="user_access_evidence",
                    error=str(e),
                )
            )

    # Logs
    try:
        logs = await gateway.fetch_logs(limit=100)
        log_text = "\n".join(f"{l.timestamp} {l.topic} {l.message}" for l in logs)
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.LOG,
                topic="log",
                raw_output=log_text,
                collected_at=datetime.now(),
                collection_method="fetch_logs",
            )
        )
    except Exception as e:
        bundle.missing_sources.append("log")
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.LOG,
                topic="log",
                raw_output="",
                collected_at=datetime.now(),
                collection_method="fetch_logs",
                error=str(e),
            )
        )

    # Basic ping probe to default gateway (8.8.8.8 as fallback)
    try:
        probe_spec = ProbeSpec(
            probe_type="ping",
            target="8.8.8.8",
            count=3,
            timeout_seconds=5,
        )
        runner = ProbeRunner(gateway)
        result = await runner.run(probe_spec)
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.PROBE,
                topic="ping_default",
                raw_output=result.raw_output,
                collected_at=datetime.now(),
                collection_method="probe",
                structured_data={
                    "success": result.success,
                    "loss_percent": result.loss_percent,
                    "packets_received": result.packets_received,
                },
            )
        )
    except Exception as e:
        bundle.missing_sources.append("probe_ping")
        bundle.items.append(
            EvidenceItem(
                id=str(uuid.uuid4()),
                source=EvidenceSource.PROBE,
                topic="ping_default",
                raw_output="",
                collected_at=datetime.now(),
                collection_method="probe",
                error=str(e),
            )
        )

    bundle.collection_completed_at = datetime.now()
    logger.info(
        "evidence_collection_complete",
        extra={
            "items_count": len(bundle.items),
            "missing_sources": bundle.missing_sources,
        },
    )
    return bundle
