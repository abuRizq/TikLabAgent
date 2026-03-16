"""CLI entry point for TikLabAgent."""

import asyncio
import sys
from pathlib import Path

from tiklab_agent.config import AgentSettings
from tiklab_agent.domain.models import ProblemInput
from tiklab_agent.flow.engine import DynamicFlowEngine
from tiklab_agent.store.sqlite import get_connection, init_schema


def main() -> None:
    """Entry point for tiklab-agent command."""
    if len(sys.argv) < 2:
        print("Usage: tiklab-agent serve | diagnose <description>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "serve":
        _serve()
    elif cmd == "diagnose":
        if len(sys.argv) < 3:
            print("Usage: tiklab-agent diagnose <problem description>")
            sys.exit(1)
        desc = " ".join(sys.argv[2:])
        asyncio.run(_diagnose(desc))
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


def _serve() -> None:
    """Start uvicorn server."""
    import uvicorn

    from tiklab_agent.app import create_app

    settings = AgentSettings()
    app = create_app(settings)
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
    )


async def _diagnose(description: str) -> None:
    """Create session, run explore+converge, print result."""
    settings = AgentSettings()
    conn = await get_connection(settings.db_path)
    await init_schema(conn)

    engine = DynamicFlowEngine(db_conn=conn, settings=settings)
    input_data = ProblemInput(description=description)

    print("Starting session...")
    ctx = await engine.start_session(input_data)
    print(f"Session: {ctx.id}")
    print(f"Phase: {ctx.phase}")

    if ctx.phase == "advisory" and ctx.advisory_result:
        print("\n--- Advisory (router unreachable) ---")
        a = ctx.advisory_result
        print(f"Reason: {a.reason}")
        for step in a.manual_steps:
            print(f"  - {step}")
        await conn.close()
        return

    print("\nCollecting evidence...")
    await engine.explore(ctx)
    print(f"Collected {len(ctx.evidence.items)} evidence items")

    print("\nRunning diagnosis...")
    result = await engine.converge(ctx)
    print(f"Outcome: {result.outcome}")
    print(f"Next phase: {result.next_phase}")

    if ctx.advisory_result:
        print("\n--- Advisory ---")
        a = ctx.advisory_result
        print(f"Reason: {a.reason}")
        print(f"Confidence: {a.confidence:.0%}")
        for step in a.manual_steps:
            print(f"  - {step}")
        if a.probable_causes:
            print("Probable causes:")
            for h in a.probable_causes:
                print(f"  - {h.description} ({h.confidence_score:.0%})")
    elif ctx.diagnosis:
        print("\n--- Diagnosis ---")
        d = ctx.diagnosis
        print(f"Confidence: {d.confidence:.0%}")
        if d.leading_hypothesis:
            print(f"Leading: {d.leading_hypothesis.description}")
        for h in d.hypotheses:
            print(f"  - {h.description} ({h.confidence_score:.0%})")

    await conn.close()
