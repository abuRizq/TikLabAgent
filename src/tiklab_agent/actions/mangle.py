"""Mangle rule capsules for PCC and load balancing."""

from tiklab_agent.actions.capsule import BaseCapsule
from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    HealthCheck,
    SnapshotSpec,
    TargetSelector,
)


class AddMangleRule(BaseCapsule):
    """
    Add a PCC mangle rule for load balancing.
    Inverse removes by comment tag.
    """

    def __init__(
        self,
        session_id: str,
        *,
        chain: str = "prerouting",
        action: str = "mark-connection",
        matcher: str = "",
    ) -> None:
        super().__init__(session_id)
        self._chain = chain
        self._action = action
        self._matcher = matcher.strip()

    @property
    def id(self) -> str:
        return "add_mangle_rule"

    def summary(self) -> str:
        return f"Add mangle rule: chain={self._chain} action={self._action} for PCC"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip firewall mangle",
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
        cmd = "/ip firewall mangle add " + " ".join(parts)
        return [RouterCommandSpec(command=cmd, comment=self._comment_tag())]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify mangle rule exists",
                check_command=RouterCommandSpec(
                    command=f'/ip firewall mangle print where comment="{self._comment_tag()}"'
                ),
                success_pattern="comment:",
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/ip firewall mangle remove [find comment="{self._comment_tag()}"]',
                comment=self._comment_tag(),
            )
        ]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.LOW


class RemoveMangleRule(BaseCapsule):
    """
    Remove a mangle rule by comment.
    Inverse re-adds with captured parameters from before-snapshot.
    """

    def __init__(
        self,
        session_id: str,
        *,
        target_comment: str,
        restore_chain: str,
        restore_action: str,
        restore_matcher: str,
        restore_new_connection_mark: str | None = None,
        restore_passthrough: bool = True,
    ) -> None:
        super().__init__(session_id)
        self._target_comment = target_comment
        self._restore_chain = restore_chain
        self._restore_action = restore_action
        self._restore_matcher = restore_matcher
        self._restore_new_connection_mark = restore_new_connection_mark
        self._restore_passthrough = restore_passthrough

    @property
    def id(self) -> str:
        return "remove_mangle_rule"

    def summary(self) -> str:
        return f"Remove mangle rule with comment={self._target_comment}"

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/ip firewall mangle",
            match_field="comment",
            match_value=self._target_comment,
            comment_tag=self._target_comment,
        )

    def before_snapshots(self) -> list[SnapshotSpec]:
        return [
            SnapshotSpec(
                description="Capture mangle rule before removal",
                command=RouterCommandSpec(
                    command=f'/ip firewall mangle print detail where comment="{self._target_comment}"'
                ),
            )
        ]

    def apply(self) -> list[RouterCommandSpec]:
        return [
            RouterCommandSpec(
                command=f'/ip firewall mangle remove [find comment="{self._target_comment}"]',
                comment=self._target_comment,
            )
        ]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description="Verify mangle rule was removed",
                check_command=RouterCommandSpec(
                    command=f'/ip firewall mangle print count-only where comment="{self._target_comment}"'
                ),
                success_pattern="0",
                failure_pattern="1",
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        parts = [
            f"chain={self._restore_chain}",
            f"action={self._restore_action}",
            f'comment="{self._target_comment}"',
        ]
        if self._restore_new_connection_mark:
            parts.insert(2, f"new-connection-mark={self._restore_new_connection_mark}")
        parts.append(f"passthrough={'yes' if self._restore_passthrough else 'no'}")
        if self._restore_matcher:
            parts.append(self._restore_matcher)
        cmd = "/ip firewall mangle add " + " ".join(parts)
        return [RouterCommandSpec(command=cmd, comment=self._target_comment)]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.MEDIUM
