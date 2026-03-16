"""User access repair capsules: AssignExistingUserToGroup."""

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    Condition,
    HealthCheck,
    SnapshotSpec,
    TargetSelector,
)
from tiklab_agent.actions.capsule import BaseCapsule

# Groups that grant full administrative access; demoting the only user in these risks lockout
FULL_ACCESS_GROUPS = frozenset({"full"})


class AssignExistingUserToGroup(BaseCapsule):
    """
    Assign an existing user to a target group.
    Inverse restores original group from snapshot.
    Includes lockout-risk precondition when demoting from a full-access group.
    """

    def __init__(
        self,
        session_id: str,
        *,
        username: str,
        target_group: str,
        original_group: str | None = None,
    ) -> None:
        super().__init__(session_id)
        self._username = username
        self._target_group = target_group
        self._original_group = original_group

    @property
    def id(self) -> str:
        return "assign_existing_user_to_group"

    def summary(self) -> str:
        return (
            f"Assign user '{self._username}' to group '{self._target_group}'"
            + (f" (from '{self._original_group}')" if self._original_group else "")
        )

    def target_selector(self) -> TargetSelector:
        return TargetSelector(
            resource_path="/user",
            match_field="name",
            match_value=self._username,
            comment_tag=None,
        )

    def preconditions(self) -> list[Condition]:
        """Lockout guard: when demoting from full-access, require at least one other full-access admin."""
        preconds: list[Condition] = []
        if self._original_group and self._original_group in FULL_ACCESS_GROUPS:
            preconds.append(
                Condition(
                    description="Lockout guard: at least one other full-access admin remains",
                    check_command=RouterCommandSpec(
                        command='/user print detail where group="full"'
                    ),
                    expected_pattern=r"name=.*\n.*name=",
                )
            )
        return preconds

    def before_snapshots(self) -> list[SnapshotSpec]:
        return [
            SnapshotSpec(
                description="Capture user group before assignment",
                command=RouterCommandSpec(
                    command=f'/user print detail where name="{self._username}"'
                ),
            )
        ]

    def apply(self) -> list[RouterCommandSpec]:
        cmd = f'/user set [find name="{self._username}"] group="{self._target_group}"'
        return [RouterCommandSpec(command=cmd, comment=self._comment_tag())]

    def post_checks(self) -> list[HealthCheck]:
        return [
            HealthCheck(
                description=f"Verify user {self._username} is in group {self._target_group}",
                check_command=RouterCommandSpec(
                    command=f'/user print detail where name="{self._username}"'
                ),
                success_pattern=f'group={self._target_group}',
                failure_pattern=None,
            )
        ]

    def inverse(self) -> list[RouterCommandSpec]:
        group = self._original_group
        if group is None:
            raise ValueError(
                "original_group required for inverse; "
                "capture from before_snapshot at plan build time"
            )
        cmd = f'/user set [find name="{self._username}"] group="{group}"'
        return [RouterCommandSpec(command=cmd, comment=f"inverse-{self._comment_tag()}")]

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def risk_level(self) -> RiskLevel:
        return RiskLevel.MEDIUM
