"""Integration test for explore + converge flow (US1)."""

import asyncio
from pathlib import Path

import pytest

from tiklab_agent.config import AgentSettings
from tiklab_agent.domain.models import ProblemInput
from tiklab_agent.flow.engine import DynamicFlowEngine
from tiklab_agent.store.sqlite import get_connection, init_schema
from tests.mocks.gateway import FakeRouterGateway


@pytest.fixture
async def db_conn(tmp_path):
    """Temporary SQLite connection."""
    path = tmp_path / "test.db"
    conn = await get_connection(str(path))
    await init_schema(conn)
    yield conn
    await conn.close()


@pytest.fixture
def fake_gateway():
    """Fake router gateway for testing."""
    return FakeRouterGateway()


@pytest.fixture
def engine(db_conn, fake_gateway):
    """Flow engine with fake gateway and test playbook."""
    from tiklab_agent.config import RouterConnection

    from tests.mocks.test_playbook import TestPlaybook

    registry = __import__("tiklab_agent.playbooks.registry", fromlist=["PlaybookRegistry"]).PlaybookRegistry()
    registry.register(TestPlaybook())
    settings = AgentSettings(
        router=RouterConnection(host="localhost", port=22),
        db_path=":memory:",
    )
    return DynamicFlowEngine(
        db_conn=db_conn,
        settings=settings,
        registry=registry,
        gateway=fake_gateway,
    )


@pytest.mark.asyncio
async def test_start_session_creates_context(engine, db_conn):
    """start_session creates SessionContext with identity."""
    inp = ProblemInput(description="WAN2 unstable")
    ctx = await engine.start_session(inp)
    assert ctx.id
    assert ctx.problem_description == "WAN2 unstable"
    assert ctx.router_identity is not None
    assert ctx.phase == "explore"


@pytest.mark.asyncio
async def test_explore_collects_evidence(engine, db_conn):
    """explore populates evidence bundle."""
    from tiklab_agent.store.sessions import load_session

    inp = ProblemInput(description="load balancing broken")
    ctx = await engine.start_session(inp)
    await engine.explore(ctx)
    assert len(ctx.evidence.items) > 0
    loaded = await load_session(db_conn, ctx.id)
    assert loaded is not None
    assert len(loaded.evidence.items) == len(ctx.evidence.items)


@pytest.mark.asyncio
async def test_converge_produces_diagnosis_or_advisory(engine, db_conn):
    """converge produces diagnosis or advisory."""
    inp = ProblemInput(description="load balancing broken")
    ctx = await engine.start_session(inp)
    await engine.explore(ctx)
    result = await engine.converge(ctx)
    assert result.outcome in ("plan_ready", "advisory_only")
    assert result.next_phase in ("pending_approval", "advisory")
    if result.next_phase == "advisory":
        assert ctx.advisory_result is not None
        assert ctx.advisory_result.manual_steps
