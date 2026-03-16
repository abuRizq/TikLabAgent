"""Router command specification and result models."""

from pydantic import BaseModel


class RouterCommandSpec(BaseModel):
    """Transport-agnostic command descriptor for RouterOS CLI."""

    command: str
    expected_output_pattern: str | None = None
    timeout_seconds: int = 30
    error_patterns: list[str] = []
    comment: str | None = None


class RouterCommandResult(BaseModel):
    """Result of executing a RouterCommandSpec."""

    command: RouterCommandSpec
    raw_output: str
    success: bool
    error_message: str | None = None
    elapsed_ms: int
