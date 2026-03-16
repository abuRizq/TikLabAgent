"""SessionContext persistence to SQLite."""

from datetime import datetime

from tiklab_agent.domain.models import SessionContext


async def save_session(conn, ctx: SessionContext) -> None:
    """Persist SessionContext to the sessions table."""
    context_json = ctx.model_dump_json()
    await conn.execute(
        """
        INSERT OR REPLACE INTO sessions (id, problem_description, phase, context, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            ctx.id,
            ctx.problem_description,
            ctx.phase,
            context_json,
            ctx.created_at.isoformat(),
            ctx.updated_at.isoformat(),
        ),
    )
    await conn.commit()


async def load_session(conn, session_id: str) -> SessionContext | None:
    """Load SessionContext by session_id. Returns None if not found."""
    cursor = await conn.execute(
        "SELECT context FROM sessions WHERE id = ?",
        (session_id,),
    )
    row = await cursor.fetchone()
    if row is None:
        return None
    return SessionContext.model_validate_json(row["context"])


async def list_active_sessions(conn) -> list[tuple[str, str, datetime]]:
    """Return list of (session_id, problem_description, updated_at) for active sessions."""
    cursor = await conn.execute(
        """
        SELECT id, problem_description, updated_at FROM sessions
        ORDER BY updated_at DESC
        """,
    )
    rows = await cursor.fetchall()
    return [
        (r["id"], r["problem_description"], datetime.fromisoformat(r["updated_at"])) for r in rows
    ]
