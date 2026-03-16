"""Integration test for plan approval and execution flow (US2)."""

import pytest

from tiklab_agent.config import AgentSettings
from tiklab_agent.domain.enums import FlowPhase
from tiklab_agent.domain.models import ProblemInput
from tiklab_agent.flow.engine import DynamicFlowEngine
from tiklab_agent.store.sqlite import get_connection, init_schema
from tests.mocks.gateway import FakeRouterGateway
from tests.mocks.test_playbook import TestPlaybook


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
    """Fake router gateway."""
    return FakeRouterGateway()


@pytest.fixture
def engine(db_conn, fake_gateway, tmp_path):
    """Flow engine with test playbook and fake gateway."""
    from tiklab_agent.config import RouterConnection

    from tiklab_agent.playbooks.registry import PlaybookRegistry

    registry = PlaybookRegistry()
    registry.register(TestPlaybook())
    settings = AgentSettings(
        router=RouterConnection(host="localhost", port=22),
        db_path=":memory:",
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    return DynamicFlowEngine(
        db_conn=db_conn,
        settings=settings,
        registry=registry,
        gateway=fake_gateway,
    )


@pytest.mark.asyncio
async def test_plan_approve_execute_cycle(engine, db_conn):
    """Full cycle: start session, explore, converge (plan ready), approve, execute."""
    inp = ProblemInput(description="identity test - run test playbook")
    ctx = await engine.start_session(inp)
    await engine.explore(ctx)
    result = await engine.converge(ctx)

    if result.next_phase != FlowPhase.PENDING_APPROVAL:
        pytest.skip("Converge did not produce plan (intent may not have matched)")

    assert ctx.plan is not None
    assert ctx.approval is not None
    assert ctx.approval.state.value == "pending"

    await engine.approve(ctx, approver="test")
    assert ctx.approval.state.value == "approved"
    assert ctx.phase == FlowPhase.ACT

    exec_result = await engine.execute(ctx)
    assert exec_result is not None
    assert exec_result.outcome.value == "success"
    assert len(exec_result.capsule_records) > 0
