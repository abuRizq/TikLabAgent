"""Firewall and NAT capsules for dual-WAN and general rules."""

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    HealthCheck,
    TargetSelector,
)
from tiklab_agent.actions.capsule import BaseCapsule


class AddNatMasquerade(BaseCapsule):
    """
    Add NAT masquerade rule for outbound traffic on an interface.
    Inverse removes by comment tag.
    """

    def __init__(
        self,
        session_id: str,
        *,
        out_interface: str,
        comment: str | None = None,
    ) -> None:
        super().__init__(session_id)
        self._out_interface = out_interface
        self._comment = comment or self._comment_tag()

    @property
    def id(self) -> str:
        return "add_nat_masquerade"

    def summary(self) -> str:
        return f"Add NAT masquerade for out-interface {self._out_interface}"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip firewall nat",
            match_field="comment",
            match_value=self._comment,
            comment_tag=self._comment,
        )

    def apply(self) -> list[RouterCommandSpec]:
        cmd = (
            f'/ip firewall nat add action=masquerade '
            f'out-interface={self._out_interface} '
            f'comment="{self._comment}"'
        )
        return [RouterCommandSpec(command=cmd, comment=self._comment)]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify NAT masquerade rule exists",
                check_command=RouterCommandSpec(
                    command=f'/ip firewall nat print where comment="{self._comment}"'
                ),
                success_pattern="masquerade",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/ip firewall nat remove [find comment="{self._comment}"]',
                comment=self._comment,
            )
        ]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.LOW


class InsertFirewallRule(BaseCapsule):
    """
    Insert a general firewall rule at a specific position.
    Inverse removes by comment tag.
    """

    def __init__(
        self,
        session_id: str,
        *,
        chain: str = "forward",
        action: str = "accept",
        matcher: str = "",
        place_before: int | None = None,
    ) -> None:
        super().__init__(session_id)
        self._chain = chain
        self._action = action
        self._matcher = matcher.strip()
        self._place_before = place_before

    @property
    def id(self) -> str:
        return "insert_firewall_rule"

    def summary(self) -> str:
        return f"Insert firewall rule: chain={self._chain} action={self._action}"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip firewall filter",
            match_field="comment",
            match_value=self._comment_tag(),
            comment_tag=self._comment_tag(),
        )

    def apply(self) -> list[RouterCommandSpec]:
        parts = [
            f"chain={self._chain}",
            f"action={self._action}",
            f'comment="{self._comment_tag()}"',
        ]
        if self._matcher:
            parts.append(self._matcher)
        if self._place_before is not None:
            parts.append(f"place-before={self._place_before}")
        cmd = "/ip firewall filter add " + " ".join(parts)
        return [RouterCommandSpec(command=cmd, comment=self._comment_tag())]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify firewall rule exists",
                check_command=RouterCommandSpec(
                    command=f'/ip firewall filter print where comment="{self._comment_tag()}"'
                ),
                success_pattern="comment:",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/ip firewall filter remove [find comment="{self._comment_tag()}"]',
                comment=self._comment_tag(),
            )
        ]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.LOW
