"""Filesystem-based storage for export baselines, backups, snapshots, evidence."""

from pathlib import Path


def get_session_dir(artifacts_root: str, session_id: str) -> Path:
    """Return the session-scoped directory for artifacts."""
    path = Path(artifacts_root) / "sessions" / session_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def store_export_baseline(
    artifacts_root: str, session_id: str, content: str, filename: str | None = None
) -> str:
    """Store config export baseline. Returns file path."""
    session_dir = get_session_dir(artifacts_root, session_id)
    name = filename or "export_baseline.rsc"
    path = session_dir / name
    path.write_text(content, encoding="utf-8")
    return str(path)


def store_backup_ref(
    artifacts_root: str, session_id: str, backup_filename: str
) -> str:
    """Record backup filename (backup stays on router). Returns metadata path."""
    session_dir = get_session_dir(artifacts_root, session_id)
    path = session_dir / "backup_ref.txt"
    path.write_text(backup_filename, encoding="utf-8")
    return str(path)


def store_snapshot(
    artifacts_root: str,
    session_id: str,
    capsule_id: str,
    snapshot_name: str,
    content: str,
) -> str:
    """Store targeted snapshot for a capsule. Returns file path."""
    session_dir = get_session_dir(artifacts_root, session_id)
    subdir = session_dir / "snapshots" / capsule_id
    subdir.mkdir(parents=True, exist_ok=True)
    path = subdir / f"{snapshot_name}.txt"
    path.write_text(content, encoding="utf-8")
    return str(path)


def store_evidence_file(
    artifacts_root: str, session_id: str, source: str, topic: str, content: str
) -> str:
    """Store evidence file. Returns file path."""
    session_dir = get_session_dir(artifacts_root, session_id)
    evidence_dir = session_dir / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    safe_source = source.replace("/", "_").replace(" ", "_")
    safe_topic = topic.replace("/", "_").replace(" ", "_")
    path = evidence_dir / f"{safe_source}_{safe_topic}.txt"
    path.write_text(content, encoding="utf-8")
    return str(path)


def load_artifact(artifacts_root: str, session_id: str, relative_path: str) -> str:
    """Load artifact content by relative path within session dir."""
    session_dir = get_session_dir(artifacts_root, session_id)
    path = session_dir / relative_path
    return path.read_text(encoding="utf-8")


def list_session_artifacts(
    artifacts_root: str, session_id: str
) -> list[tuple[str, str]]:
    """List (artifact_type, file_path) for a session."""
    session_dir = Path(artifacts_root) / "sessions" / session_id
    if not session_dir.exists():
        return []
    result: list[tuple[str, str]] = []
    for f in session_dir.rglob("*"):
        if f.is_file():
            rel = str(f.relative_to(session_dir))
            if rel.startswith("snapshots/"):
                artifact_type = "snapshot"
            elif rel.startswith("evidence/"):
                artifact_type = "evidence"
            elif "export" in rel or rel.endswith(".rsc"):
                artifact_type = "export_baseline"
            elif "backup" in rel:
                artifact_type = "backup"
            else:
                artifact_type = "other"
            result.append((artifact_type, str(f)))
    return result
