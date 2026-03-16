"""PlaybookRegistry for matching playbooks by intent."""

from tiklab_agent.domain.models import Intent

from tiklab_agent.playbooks.protocol import Playbook


class PlaybookRegistry:
    """Registry of playbooks with match-by-intent and get-by-id."""

    def __init__(self) -> None:
        self._playbooks: dict[str, Playbook] = {}

    def register(self, playbook: Playbook) -> None:
        """Register a playbook. Raises on duplicate id."""
        pid = playbook.manifest.id
        if pid in self._playbooks:
            raise ValueError(f"Playbook already registered: {pid}")
        self._playbooks[pid] = playbook

    def match(self, intent: Intent) -> list[Playbook]:
        """Return all playbooks that support the given intent, ordered by manifest priority."""
        matches = [p for p in self._playbooks.values() if p.supports(intent)]
        return sorted(
            matches,
            key=lambda p: (
                p.manifest.risk_class.value,
                -p.manifest.default_confidence_threshold,
            ),
        )

    def get(self, playbook_id: str) -> Playbook:
        """Return a playbook by id. Raises KeyError if not found."""
        if playbook_id not in self._playbooks:
            raise KeyError(f"Playbook not found: {playbook_id}")
        return self._playbooks[playbook_id]

    def all(self) -> list[Playbook]:
        """Return all registered playbooks."""
        return list(self._playbooks.values())
