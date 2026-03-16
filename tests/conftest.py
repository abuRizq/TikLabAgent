"""Shared pytest fixtures for TikLabAgent tests."""

import pytest

from tiklab_agent.domain.identity import RouterIdentity
from tiklab_agent.domain.models import LogEntry

from tests.mocks.gateway import FakeRouterGateway
from tests.mocks.test_playbook import TestCapsule, TestPlaybook


@pytest.fixture
def fake_router_gateway() -> FakeRouterGateway:
    """FakeRouterGateway with default canned responses."""
    return FakeRouterGateway()


@pytest.fixture
def fake_router_gateway_with_identity() -> FakeRouterGateway:
    """FakeRouterGateway with custom identity."""
    identity = RouterIdentity(
        identity="lab-router",
        serial_number="LAB001",
        board_name="hEX",
        version="7.15",
    )
    return FakeRouterGateway(identity=identity)


@pytest.fixture
def test_capsule() -> TestCapsule:
    """TestCapsule for pipeline validation."""
    return TestCapsule(session_id="test-session-123")


@pytest.fixture
def test_playbook() -> TestPlaybook:
    """TestPlaybook implementing Playbook Protocol."""
    return TestPlaybook()
