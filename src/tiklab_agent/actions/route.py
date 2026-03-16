"""Route modification capsules for failover and load balancing."""

from tiklab_agent.actions.capsule import BaseCapsule
from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    HealthCheck,
    SnapshotSpec,
    TargetSelector,
)


class UpdateRouteDistance(BaseCapsule):
    """
    Update route distance for failover priority.
    Inverse restores original distance from snapshot.
    """

    def __init__(
        self,
        session_id: str,
        *,
        route_selector: str,
        gateway: str,
        new_distance: int,
        original_distance: int | None = None,
    ) -> None:
        super().__init__(session_id)
        self._route_selector = route_selector
        self._gateway = gateway
        self._new_distance = new_distance
        self._original_distance = original_distance

    @property
    def id(self) -> str:
        return "update_route_distance"

    def summary(self) -> str:
        return f"Set route distance to {self._new_distance} for gateway {self._gateway}"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip route",
            match_field="gateway",
            match_value=self._gateway,
            comment_tag=None,
        )

    def before_snapshots(self) -> list[SnapshotSpec]:
        return [
            SnapshotSpec(
                description="Capture current route distance before change",
                command=RouterCommandSpec(
                    command=f'/ip route print where gateway="{self._gateway}"'
                ),
            )
        ]

    def apply(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f"/ip route set [{self._route_selector}] distance={self._new_distance}",
                comment=f"distance={self._new_distance}",
            )
        ]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify route distance was updated",
                check_command=RouterCommandSpec(
                    command=f'/ip route print where gateway="{self._gateway}"'
                ),
                success_pattern=f"distance={self._new_distance}",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        dist = self._original_distance
        if dist is None:
            raise ValueError(
                "original_distance required for inverse; "
                "capture from before_snapshot at plan build time"
            )
        return [
            RouterCommandSpec(
                command=f"/ip route set [{self._route_selector}] distance={dist}",
                comment=f"distance={dist}",
            )
        ]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.LOW
