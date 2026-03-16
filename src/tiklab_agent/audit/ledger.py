"""Append-only AuditLedger for immutable event recording."""

import json
import uuid
from datetime import datetime

from tiklab_agent.domain.enums import FlowPhase
from tiklab_agent.domain.models import AuditEntry


class AuditLedger:
    """Append-only ledger for session events."""

    def __init__(self, conn) -> None:
        """Initialize with an aiosqlite connection."""
        self._conn = conn

    async def record(
        self,
        session_id: str,
        phase: FlowPhase,
        action: str,
        *,
        inputs: dict | None = None,
        outputs: dict | None = None,
        outcome: str | None = None,
        error: str | None = None,
    ) -> AuditEntry:
        """Append an immutable audit entry."""
        entry = AuditEntry(
            id=str(uuid.uuid4()),
            session_id=session_id,
            timestamp=datetime.now(),
            phase=phase,
            action=action,
            inputs=inputs,
            outputs=outputs,
            outcome=outcome,
            error=error,
        )
        await self._conn.execute(
            """
            INSERT INTO audit_entries (id, session_id, timestamp, phase, action, inputs, outputs, outcome, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.id,
                entry.session_id,
                entry.timestamp.isoformat(),
                entry.phase,
                entry.action,
                _json_or_none(entry.inputs),
                _json_or_none(entry.outputs),
                entry.outcome,
                entry.error,
            ),
        )
        await self._conn.commit()
        return entry

    async def query_by_session(self, session_id: str) -> list[AuditEntry]:
        """Return all entries for a session, ordered by timestamp."""
        cursor = await self._conn.execute(
            """
            SELECT id, session_id, timestamp, phase, action, inputs, outputs, outcome, error
            FROM audit_entries WHERE session_id = ? ORDER BY timestamp
            """,
            (session_id,),
        )
        rows = await cursor.fetchall()
        return [_row_to_entry(row) for row in rows]

    async def query_by_phase(self, session_id: str, phase: FlowPhase) -> list[AuditEntry]:
        """Return entries for a session and phase."""
        cursor = await self._conn.execute(
            """
            SELECT id, session_id, timestamp, phase, action, inputs, outputs, outcome, error
            FROM audit_entries WHERE session_id = ? AND phase = ? ORDER BY timestamp
            """,
            (session_id, phase),
        )
        rows = await cursor.fetchall()
        return [_row_to_entry(row) for row in rows]


def _json_or_none(obj: dict | None) -> str | None:
    if obj is None:
        return None
    return json.dumps(obj)


def _row_to_entry(row) -> AuditEntry:
    return AuditEntry(
        id=row["id"],
        session_id=row["session_id"],
        timestamp=datetime.fromisoformat(row["timestamp"]),
        phase=FlowPhase(row["phase"]),
        action=row["action"],
        inputs=json.loads(row["inputs"]) if row["inputs"] else None,
        outputs=json.loads(row["outputs"]) if row["outputs"] else None,
        outcome=row["outcome"],
        error=row["error"],
    )
