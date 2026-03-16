"""Hotspot recovery capsules: RepairHotspotProfile, RepairBridgeBinding."""

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    HealthCheck,
    SnapshotSpec,
    TargetSelector,
)
from tiklab_agent.actions.capsule import BaseCapsule


class RepairHotspotProfile(BaseCapsule):
    """
    Repair hotspot profile: set local-address, address-pool, dns-name.
    Inverse restores original values from snapshot.
    """

    def __init__(
        self,
        session_id: str,
        *,
        profile_name: str,
        local_address: str,
        address_pool: str,
        dns_name: str,
        original_local_address: str | None = None,
        original_address_pool: str | None = None,
        original_dns_name: str | None = None,
    ) -> None:
        super().__init__(session_id)
        self._profile_name = profile_name
        self._local_address = local_address
        self._address_pool = address_pool
        self._dns_name = dns_name
        self._original_local_address = original_local_address
        self._original_address_pool = original_address_pool
        self._original_dns_name = original_dns_name

    @property
    def id(self) -> str:
        return "repair_hotspot_profile"

    def summary(self) -> str:
        return (
            f"Repair hotspot profile '{self._profile_name}': "
            f"local-address={self._local_address}, pool={self._address_pool}"
        )

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip hotspot profile",
            match_field="name",
            match_value=self._profile_name,
            comment_tag=None,
        )

    def before_snapshots(self) -> list[SnapshotSpec]:
        return [
            SnapshotSpec(
                description="Capture hotspot profile before repair",
                command=RouterCommandSpec(
                    command=f'/ip hotspot profile print detail where name="{self._profile_name}"'
                ),
            )
        ]

    def apply(self) -> list[RouterCommandSpec]:
        parts = [
            f'[find name="{self._profile_name}"]',
            f"local-address={self._local_address}",
            f"address-pool={self._address_pool}",
            f'dns-name="{self._dns_name}"',
        ]
        cmd = "/ip hotspot profile set " + " ".join(parts)
        return [RouterCommandSpec(command=cmd, comment=self._comment_tag())]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify hotspot profile has correct local-address",
                check_command=RouterCommandSpec(
                    command=f'/ip hotspot profile print where name="{self._profile_name}"'
                ),
                success_pattern=f"local-address={self._local_address}",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        loc = self._original_local_address
        pool = self._original_address_pool
        dns = self._original_dns_name
        if loc is None or pool is None or dns is None:
            raise ValueError(
                "original_* required for inverse; "
                "capture from before_snapshot at plan build time"
            )
        parts = [
            f'[find name="{self._profile_name}"]',
            f"local-address={loc}",
            f"address-pool={pool}",
            f'dns-name="{dns}"',
        ]
        cmd = "/ip hotspot profile set " + " ".join(parts)
        return [RouterCommandSpec(command=cmd, comment=f"inverse-{self._comment_tag()}")]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.MEDIUM


class RepairBridgeBinding(BaseCapsule):
    """
    Add bridge port binding: interface to bridge.
    Inverse removes by comment tag.
    Connectivity impact: expected_transient_disconnect (bridge port add can briefly affect management).
    """

    def __init__(
        self,
        session_id: str,
        *,
        bridge_name: str,
        interface_name: str,
    ) -> None:
        super().__init__(session_id)
        self._bridge_name = bridge_name
        self._interface_name = interface_name

    @property
    def id(self) -> str:
        return "repair_bridge_binding"

    def summary(self) -> str:
        return (
            f"Add bridge port: interface {self._interface_name} to bridge {self._bridge_name}"
        )

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/interface bridge port",
            match_field="comment",
            match_value=self._comment_tag(),
            comment_tag=self._comment_tag(),
        )

    def apply(self) -> list[RouterCommandSpec]:
        cmd = (
            f'/interface bridge port add '
            f'bridge="{self._bridge_name}" '
            f'interface="{self._interface_name}" '
            f'comment="{self._comment_tag()}"'
        )
        return [RouterCommandSpec(command=cmd, comment=self._comment_tag())]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify bridge port exists",
                check_command=RouterCommandSpec(
                    command=f'/interface bridge port print where comment="{self._comment_tag()}"'
                ),
                success_pattern="interface:",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/interface bridge port remove [find comment="{self._comment_tag()}"]',
                comment=self._comment_tag(),
            )
        ]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.EXPECTED_TRANSIENT_DISCONNECT

    def max_disconnect_seconds(self) -> int | None:
        return 15

    def risk_level(self) -> RiskLevel:
        return RiskLevel.MEDIUM
