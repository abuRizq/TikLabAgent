"""ActionCapsule protocol and base implementation."""

from abc import ABC, abstractmethod
from typing import Protocol

from tiklab_agent.domain.commands import RouterCommandSpec
from tiklab_agent.domain.enums import ConnectivityImpact, RiskLevel
from tiklab_agent.domain.models import (
    Condition,
    HealthCheck,
    SnapshotSpec,
    TargetSelector,
)


class ActionCapsule(Protocol):
    """Bounded, reversible, self-describing operation unit."""

    @property
    def id(self) -> str:
        """Unique capsule identifier."""
        ...

    def summary(self) -> str:
        """Human-readable description of what this capsule does."""
        ...

    def target_selector(self) -> TargetSelector:
        """The bounded object or selector this capsule targets."""
        ...

    def preconditions(self) -> list[Condition]:
        """Conditions that must be true before apply()."""
        ...

    def before_snapshots(self) -> list[SnapshotSpec]:
        """Targeted snapshots to capture before apply()."""
        ...

    def apply(self) -> list[RouterCommandSpec]:
        """The commands to execute."""
        ...

    def post_checks(self) -> list[HealthCheck]:
        """Health checks to run after apply()."""
        ...

    def inverse(self) -> list[RouterCommandSpec]:
        """The exact commands to undo apply()."""
        ...

    def connectivity_impact(self) -> ConnectivityImpact:
        """Declared connectivity impact class."""
        ...

    def max_disconnect_seconds(self) -> int | None:
        """Maximum expected disconnect duration."""
        ...

    def risk_level(self) -> RiskLevel:
        """Risk classification."""
        ...


def make_comment_tag(session_id: str, capsule_id: str) -> str:
    """Generate tiklab comment tag for unambiguous inverse targeting."""
    return f"tiklab:{session_id}:{capsule_id}"


class BaseCapsule(ABC):
    """Abstract base for capsule implementations with comment-tag generation."""

    def __init__(self, session_id: str) -> None:
        self._session_id = session_id

    def _comment_tag(self) -> str:
        return make_comment_tag(self._session_id, self.id)

    @property
    @abstractmethod
    def id(self) -> str:
        ...

    @abstractmethod
    def summary(self) -> str:
        ...

    @abstractmethod
    def target_selector(self) -> TargetSelector:
        ...

    def preconditions(self) -> list[Condition]:
        return []

    def before_snapshots(self) -> list[SnapshotSpec]:
        return []

    @abstractmethod
    def apply(self) -> list[RouterCommandSpec]:
        ...

    @abstractmethod
    def post_checks(self) -> list[HealthCheck]:
        ...

    @abstractmethod
    def inverse(self) -> list[RouterCommandSpec]:
        ...

    def connectivity_impact(self) -> ConnectivityImpact:
        return ConnectivityImpact.NONE

    def max_disconnect_seconds(self) -> int | None:
        return None

    def risk_level(self) -> RiskLevel:
        return RiskLevel.LOW
