"""Unit tests for PlaybookRegistry."""

import pytest

from tiklab_agent.domain.models import IntentCandidate

from tiklab_agent.playbooks.registry import PlaybookRegistry
from tests.mocks.test_playbook import TestPlaybook


def test_registry_register_and_get() -> None:
    reg = PlaybookRegistry()
    pb = TestPlaybook()
    reg.register(pb)
    assert reg.get("test_playbook") is pb


def test_registry_match() -> None:
    reg = PlaybookRegistry()
    reg.register(TestPlaybook())
    intent = IntentCandidate(
        intent_type="test_intent",
        confidence=0.9,
        raw_input="test",
        normalized_description="test",
    )
    matches = reg.match(intent)
    assert len(matches) == 1
    assert matches[0].manifest.id == "test_playbook"


def test_registry_duplicate_raises() -> None:
    reg = PlaybookRegistry()
    reg.register(TestPlaybook())
    with pytest.raises(ValueError, match="already registered"):
        reg.register(TestPlaybook())
